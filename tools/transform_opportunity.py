"""Reference implementation of the Salesforce Opportunity -> EBS quote mapping.

Mirrors the OIC mapper + PL/SQL validation described in
salesforce-ebs/mappings/opportunity-to-quote.csv, so the rules can be unit-tested.

Usage:
    python tools/transform_opportunity.py salesforce-ebs/samples/opportunity-to-quote-request.json
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "opportunity-to-quote-request.schema.json").read_text())

# In OIC these live in lookups (SF_ACCOUNT_TO_EBS_CUSTOMER, item master). Mock values.
ACCOUNT_XREF = {"001XXXXXXXXXXXX": 1001}
ITEM_XREF = {"ABC-1001": 50101, "XYZ-2002": 50102}


class ContractError(ValueError):
    """Payload does not match the published contract -> HTTP 400, no retry."""

    def __init__(self, errors: list[dict]):
        super().__init__(f"{len(errors)} contract error(s)")
        self.errors = errors


class BusinessError(ValueError):
    """Valid payload, but the data cannot be applied (unknown customer/item)."""


@dataclass
class QuoteLine:
    inventory_item_id: int
    quantity: Decimal
    line_list_price: Decimal
    operation_code: str = "CREATE"


@dataclass
class QuoteStage:
    source_ref: str
    source_version: int
    cust_account_id: int
    currency_code: str
    total_amount: Decimal
    quote_source_code: str = "SALESFORCE"
    requested_by: str | None = None
    lines: list[QuoteLine] = field(default_factory=list)


def _money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def validate_contract(payload: dict) -> None:
    errors = [
        {
            "field": "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in e.absolute_path).lstrip(".")
            or "(root)",
            "message": e.message,
        }
        for e in sorted(Draft202012Validator(SCHEMA).iter_errors(payload), key=lambda e: list(e.absolute_path))
    ]
    if errors:
        raise ContractError(errors)


def transform(payload: dict, sf_amount: float | None = None) -> QuoteStage:
    """Validate and map an Opportunity payload to the EBS staging record."""
    validate_contract(payload)

    account = payload["accountId"]
    if account not in ACCOUNT_XREF:
        raise BusinessError(f"Salesforce account {account} has no EBS customer cross-reference")

    lines = []
    for idx, line in enumerate(payload["lines"]):
        item = line["itemNumber"]
        if item not in ITEM_XREF:
            raise BusinessError(f"lines[{idx}]: item {item} is not orderable in EBS")
        lines.append(
            QuoteLine(
                inventory_item_id=ITEM_XREF[item],
                quantity=Decimal(str(line["quantity"])),
                line_list_price=_money(line["unitPrice"]),
            )
        )

    total = _money(sum(ln.quantity * ln.line_list_price for ln in lines))
    if sf_amount is not None and abs(total - _money(sf_amount)) > Decimal("0.01"):
        raise BusinessError(f"Line total {total} does not match Salesforce amount {_money(sf_amount)}")

    return QuoteStage(
        source_ref=payload["opportunityId"],
        source_version=payload.get("version", 1),
        cust_account_id=ACCOUNT_XREF[account],
        currency_code=payload["currency"].upper(),
        total_amount=total,
        requested_by=(payload.get("requestedBy") or "").lower() or None,
        lines=lines,
    )


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    payload = json.loads(Path(argv[1]).read_text())
    try:
        stage = transform(payload)
    except ContractError as exc:
        print(json.dumps({"status": "REJECTED", "faultClass": "CONTRACT", "errors": exc.errors}, indent=2))
        return 1
    except BusinessError as exc:
        print(json.dumps({"status": "FAILED", "faultClass": "BUSINESS", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(asdict(stage), indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
