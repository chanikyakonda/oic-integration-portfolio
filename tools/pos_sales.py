"""Retail POS sales → ERP journal: validate, audit, summarise and post store sales.

Reference implementation of pos-sales-erp/README.md. One run processes one store-day file:
    1. Validate the file (header, types, dates).
    2. Audit every transaction: items + tax must equal tenders. Out-of-balance transactions are held back
       for a sales auditor; balanced ones continue.
    3. Summarise balanced transactions per store and day.
    4. Build a balanced ERP journal using the GL accounts for the target environment.

Usage:
    python tools/pos_sales.py pos-sales-erp/samples/store-sales-0104.csv --env dev
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "pos-sales-erp" / "config"
HEADER = ["STORE_ID", "BUSINESS_DATE", "REGISTER", "TXN_ID", "LINE_TYPE", "SKU", "QTY", "AMOUNT", "TENDER_TYPE"]
LINE_TYPES = {"ITEM", "TAX", "TENDER"}
CENT = Decimal("0.01")


class FileRejected(ValueError):
    """Whole-file rejection: wrong header, mixed stores or business dates."""


@dataclass
class AuditResult:
    store_id: str
    business_date: str
    balanced: dict[str, list[dict]] = field(default_factory=dict)
    held: dict[str, dict] = field(default_factory=dict)
    row_errors: list[dict] = field(default_factory=list)


def load_config(env: str) -> dict:
    path = CONFIG_DIR / f"{env}.json"
    if not path.exists():
        raise ValueError(f"Unknown environment '{env}'")
    return json.loads(path.read_text())


def audit(text: str) -> AuditResult:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or [h.strip().upper() for h in rows[0]] != HEADER:
        raise FileRejected(f"Header must be {','.join(HEADER)}")

    txns: dict[str, list[dict]] = defaultdict(list)
    stores, dates = set(), set()
    errors: list[dict] = []
    for line_no, raw in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in raw):
            continue
        rec = dict(zip(HEADER, (c.strip() for c in raw), strict=False))
        problems = []
        try:
            rec["AMOUNT"] = Decimal(rec["AMOUNT"]).quantize(CENT)
        except (InvalidOperation, KeyError):
            problems.append("AMOUNT is not a number")
        if rec.get("LINE_TYPE") not in LINE_TYPES:
            problems.append(f"LINE_TYPE must be one of {sorted(LINE_TYPES)}")
        if rec.get("LINE_TYPE") == "ITEM" and not rec.get("SKU"):
            problems.append("ITEM line needs a SKU")
        if rec.get("LINE_TYPE") == "TENDER" and not rec.get("TENDER_TYPE"):
            problems.append("TENDER line needs a TENDER_TYPE")
        try:
            date.fromisoformat(rec.get("BUSINESS_DATE", ""))
        except ValueError:
            problems.append("BUSINESS_DATE must be YYYY-MM-DD")
        if problems:
            errors.append({"line": line_no, "txn": rec.get("TXN_ID"), "errors": problems})
            continue
        stores.add(rec["STORE_ID"])
        dates.add(rec["BUSINESS_DATE"])
        txns[f'{rec["REGISTER"]}-{rec["TXN_ID"]}'].append(rec)

    if len(stores) > 1 or len(dates) > 1:
        raise FileRejected(f"One store-day per file; found stores {sorted(stores)} and dates {sorted(dates)}")
    if not txns:
        raise FileRejected("No valid transaction lines")

    result = AuditResult(store_id=stores.pop(), business_date=dates.pop(), row_errors=errors)
    bad_txns = {e["txn"] for e in errors}
    for key, lines in txns.items():
        if key.split("-", 1)[1] in bad_txns:
            result.held[key] = {"reason": "contains invalid lines"}
            continue
        sales = sum((r["AMOUNT"] for r in lines if r["LINE_TYPE"] in {"ITEM", "TAX"}), Decimal("0"))
        tenders = sum((r["AMOUNT"] for r in lines if r["LINE_TYPE"] == "TENDER"), Decimal("0"))
        if sales != tenders:
            result.held[key] = {"reason": "out of balance", "sales": str(sales), "tenders": str(tenders)}
        else:
            result.balanced[key] = lines
    return result


def summarise(result: AuditResult) -> dict:
    net_sales, tax, tenders = Decimal("0"), Decimal("0"), defaultdict(lambda: Decimal("0"))
    for lines in result.balanced.values():
        for r in lines:
            if r["LINE_TYPE"] == "ITEM":
                net_sales += r["AMOUNT"]
            elif r["LINE_TYPE"] == "TAX":
                tax += r["AMOUNT"]
            else:
                tenders[r["TENDER_TYPE"]] += r["AMOUNT"]
    return {"net_sales": net_sales, "tax": tax, "tenders": dict(sorted(tenders.items()))}


def build_journal(result: AuditResult, config: dict) -> dict:
    totals = summarise(result)
    accounts = config["gl_accounts"]
    lines = []
    for tender, amount in totals["tenders"].items():
        if amount == 0:
            continue  # e.g. a cash sale fully refunded in cash the same day
        account = accounts["tender_clearing"].get(tender)
        if account is None:
            raise ValueError(f"No clearing account for tender '{tender}' in {config['environment']}")
        lines.append({"account": account, "debit": str(amount), "credit": "0.00", "memo": f"{tender} tenders"})
    credits_out = (("net_sales", totals["net_sales"], "Net sales"), ("sales_tax", totals["tax"], "Sales tax"))
    for key, amount, memo in credits_out:
        lines.append({"account": accounts[key], "debit": "0.00", "credit": str(amount), "memo": memo})

    debits = sum(Decimal(line["debit"]) for line in lines)
    credits = sum(Decimal(line["credit"]) for line in lines)
    if debits != credits:  # cannot happen for balanced transactions; guard against future change
        raise ValueError(f"Journal out of balance: {debits} vs {credits}")

    batch_key = f"{result.store_id}|{result.business_date}"
    return {
        "ledger": config["ledger"],
        "source": "POS",
        "batchId": hashlib.sha256(batch_key.encode()).hexdigest()[:16],  # same store-day -> same id -> idempotent
        "store": result.store_id,
        "accountingDate": result.business_date,
        "costCenter": f'{config["cost_center_prefix"]}{result.store_id}',
        "lines": lines,
        "totals": {"debit": str(debits), "credit": str(credits)},
        "transactionsPosted": len(result.balanced),
        "transactionsHeld": len(result.held),
    }


def run(text: str, env: str) -> dict:
    result = audit(text)
    return {"journal": build_journal(result, load_config(env)), "held": result.held, "rowErrors": result.row_errors}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file")
    parser.add_argument("--env", default="dev")
    args = parser.parse_args(argv[1:])
    try:
        out = run(Path(args.file).read_text(), args.env)
    except FileRejected as exc:
        print(json.dumps({"fileRejected": str(exc)}, indent=2))
        return 1
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
