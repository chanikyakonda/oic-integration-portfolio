import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from tools.transform_opportunity import BusinessError, ContractError, transform

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = json.loads((ROOT / "salesforce-ebs/samples/opportunity-to-quote-request.json").read_text())
RESPONSE = json.loads((ROOT / "salesforce-ebs/samples/quote-response.json").read_text())


def payload(**changes):
    p = copy.deepcopy(SAMPLE)
    p.update(changes)
    return p


def test_happy_path_maps_header_and_lines():
    stage = transform(payload())
    assert stage.source_ref == "006XXXXXXXXXXXX"
    assert stage.cust_account_id == 1001
    assert stage.currency_code == "USD"
    assert [ln.inventory_item_id for ln in stage.lines] == [50101, 50102]
    assert stage.quote_source_code == "SALESFORCE"


def test_total_matches_sample_response():
    assert transform(payload()).total_amount == Decimal(str(RESPONSE["totalAmount"]))


def test_version_defaults_to_1():
    p = payload()
    p.pop("version")
    assert transform(p).source_version == 1


def test_requested_by_is_lowercased():
    assert transform(payload(requestedBy="Sales.Rep@Example.com")).requested_by == "sales.rep@example.com"


def test_unit_price_rounded_half_up():
    p = payload()
    p["lines"] = [{"itemNumber": "ABC-1001", "quantity": 1, "unitPrice": 10.005}]
    assert transform(p).lines[0].line_list_price == Decimal("10.01")


@pytest.mark.parametrize(
    "change, field",
    [
        ({"currency": "usd"}, "currency"),
        ({"opportunityId": "001XXXXXXXXXXXX"}, "opportunityId"),
        ({"lines": []}, "lines"),
        ({"unexpected": True}, "(root)"),
    ],
)
def test_contract_errors_name_the_field(change, field):
    with pytest.raises(ContractError) as exc:
        transform(payload(**change))
    assert field in [e["field"] for e in exc.value.errors]


def test_zero_quantity_is_contract_error():
    p = payload()
    p["lines"][1]["quantity"] = 0
    with pytest.raises(ContractError) as exc:
        transform(p)
    assert exc.value.errors[0]["field"] == "lines[1].quantity"


def test_unknown_account_is_business_error():
    with pytest.raises(BusinessError, match="no EBS customer"):
        transform(payload(accountId="001YYYYYYYYYYYY"))


def test_unknown_item_is_business_error():
    p = payload()
    p["lines"][0]["itemNumber"] = "QQQ-9999"
    with pytest.raises(BusinessError, match="not orderable"):
        transform(p)


def test_amount_mismatch_with_salesforce_is_business_error():
    with pytest.raises(BusinessError, match="does not match"):
        transform(payload(), sf_amount=12999.00)


def test_amount_within_tolerance_passes():
    assert transform(payload(), sf_amount=13000.00).total_amount == Decimal("13000.00")
