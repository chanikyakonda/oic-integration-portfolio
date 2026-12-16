import json
from datetime import date
from pathlib import Path

import pytest

from tools.legacy_to_netsuite import (
    LayoutError,
    cyymmdd_to_date,
    group_orders,
    load_layout,
    parse_records,
    plan,
    to_netsuite,
)

ROOT = Path(__file__).resolve().parent.parent
EXTRACT = (ROOT / "legacy-netsuite/samples/order-extract.txt").read_text()
STATE = json.loads((ROOT / "legacy-netsuite/samples/last-run-state.json").read_text())


@pytest.mark.parametrize(
    "raw,expected",
    [("1261214", date(2026, 12, 14)), ("0991231", date(1999, 12, 31)), ("1000101", date(2000, 1, 1))],
)
def test_cyymmdd_dates(raw, expected):
    assert cyymmdd_to_date(raw) == expected


def test_bad_date_rejected():
    with pytest.raises(LayoutError):
        cyymmdd_to_date("2026-12")


def test_implied_decimals_applied():
    orders = group_orders(parse_records(EXTRACT, load_layout()))
    line = orders["10001"]["lines"][0]
    assert (int(line["QTY"]), float(line["PRICE"])) == (12, 18.5)


def test_delta_actions_against_last_run():
    actions = {a["orderNo"]: a["action"] for a in plan(EXTRACT, STATE)["actions"]}
    assert actions == {"10001": "UPDATE", "10002": "SKIP", "20001": "CREATE", "10003": "UPDATE"}


def test_first_run_creates_open_orders_and_skips_cancelled():
    actions = {a["orderNo"]: a for a in plan(EXTRACT, {})["actions"]}
    assert actions["10003"]["action"] == "SKIP"
    assert {k for k, a in actions.items() if a["action"] == "CREATE"} == {"10001", "10002", "20001"}


def test_rerun_with_new_state_is_a_no_op():
    first = plan(EXTRACT, STATE)
    second = plan(EXTRACT, first["state"])
    assert {a["action"] for a in second["actions"]} == {"SKIP"}


def test_every_call_is_an_upsert_by_external_id():
    for a in plan(EXTRACT, {})["actions"]:
        if a["action"] != "SKIP":
            assert a["method"] == "PUT"
            assert a["path"].endswith(f"eid:{a['body']['externalId']}")


def test_transfer_order_shape():
    action = next(a for a in plan(EXTRACT, {})["actions"] if a["orderNo"] == "20001")
    body = action["body"]
    assert action["path"].startswith("/record/v1/transferOrder/")
    assert body["transferLocation"] == {"externalId": "WH-W002"}
    assert all("rate" not in i for i in body["item"]["items"])


def test_cancelled_order_is_closed():
    action = next(a for a in plan(EXTRACT, STATE)["actions"] if a["orderNo"] == "10003")
    assert action["body"]["status"] == "closed"


def test_transfer_to_same_warehouse_rejected():
    order = group_orders(parse_records(EXTRACT, load_layout()))["20001"]
    order["TO_WHSE"] = order["FROM_WHSE"]
    with pytest.raises(ValueError):
        to_netsuite(order)


def test_short_record_reports_line_number():
    with pytest.raises(LayoutError, match="Line 2"):
        parse_records(EXTRACT.splitlines()[0] + "\nD10001     001ABC\n", load_layout())


def test_non_numeric_quantity_rejected():
    bad = EXTRACT.replace("0000012000001850", "00000AB000001850")
    with pytest.raises(LayoutError, match="QTY"):
        parse_records(bad, load_layout())


def test_detail_without_header_rejected():
    with pytest.raises(LayoutError):
        group_orders(parse_records("D99999     001ABC-1001       0000001000000100\n", load_layout()))
