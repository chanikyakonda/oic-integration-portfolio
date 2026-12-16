"""Legacy fixed-width order extract → NetSuite sales and transfer orders, with delta detection.

Reference implementation of legacy-netsuite/README.md:
    1. Parse the fixed-width extract using the layout spec (no positions hard-coded in code).
    2. Group header + detail records into orders; convert CYYMMDD dates and implied decimals.
    3. Fingerprint each order and compare with the last run: NEW -> create, CHANGED -> update, same -> skip.
    4. Build NetSuite REST record payloads and upsert them by externalId (PUT .../eid:...),
       so every call is safe to retry.

Usage:
    python tools/legacy_to_netsuite.py legacy-netsuite/samples/order-extract.txt \
        legacy-netsuite/samples/last-run-state.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUT_FILE = ROOT / "legacy-netsuite" / "mappings" / "order-extract-layout.csv"


class LayoutError(ValueError):
    """A record does not match the published layout."""


def load_layout(path: Path = LAYOUT_FILE) -> dict[str, list[dict]]:
    layout: dict[str, list[dict]] = {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            layout.setdefault(row["RECORD_TYPE"], []).append(
                {
                    "field": row["FIELD"],
                    "start": int(row["START"]),
                    "length": int(row["LENGTH"]),
                    "type": row["TYPE"],
                    "decimals": int(row["IMPLIED_DECIMALS"] or 0),
                }
            )
    return layout


def cyymmdd_to_date(value: str) -> date:
    """IBM i style date: C=0 -> 19xx, C=1 -> 20xx."""
    if len(value) != 7 or not value.isdigit():
        raise LayoutError(f"Bad CYYMMDD date '{value}'")
    century, yy, mm, dd = int(value[0]), int(value[1:3]), int(value[3:5]), int(value[5:7])
    return date(1900 + century * 100 + yy, mm, dd)


def _convert(raw: str, spec: dict):
    value = raw.strip()
    if spec["type"] == "CHAR":
        return value
    if spec["type"] == "DATE":
        return cyymmdd_to_date(value).isoformat()
    if spec["type"] == "NUM":
        if not value.isdigit():
            raise LayoutError(f"{spec['field']} must be numeric, got '{raw}'")
        return Decimal(value).scaleb(-spec["decimals"])
    raise LayoutError(f"Unknown type {spec['type']}")


def parse_records(text: str, layout: dict[str, list[dict]]) -> list[dict]:
    records = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        rec_type = line[0]
        if rec_type not in layout:
            raise LayoutError(f"Line {line_no}: unknown record type '{rec_type}'")
        width = max(s["start"] + s["length"] - 1 for s in layout[rec_type])
        if len(line.rstrip("\n")) < width:
            raise LayoutError(f"Line {line_no}: expected {width} characters, got {len(line)}")
        rec = {"_type": rec_type}
        for spec in layout[rec_type]:
            raw = line[spec["start"] - 1 : spec["start"] - 1 + spec["length"]]
            try:
                rec[spec["field"]] = _convert(raw, spec)
            except LayoutError as exc:
                raise LayoutError(f"Line {line_no}: {exc}") from exc
        records.append(rec)
    return records


def group_orders(records: list[dict]) -> dict[str, dict]:
    orders: dict[str, dict] = {}
    for rec in records:
        if rec["_type"] == "H":
            orders[rec["ORDER_NO"]] = {**{k: v for k, v in rec.items() if k != "_type"}, "lines": []}
        elif rec["_type"] == "D":
            order = orders.get(rec["ORDER_NO"])
            if order is None:
                raise LayoutError(f"Detail for order {rec['ORDER_NO']} has no header")
            order["lines"].append({k: v for k, v in rec.items() if k not in {"_type", "ORDER_NO"}})
    return orders


def fingerprint(order: dict) -> str:
    return hashlib.sha256(json.dumps(order, sort_keys=True, default=str).encode()).hexdigest()


def to_netsuite(order: dict) -> dict:
    kind = order["ORDER_TYPE"]
    payload: dict = {
        "externalId": f"LEG-{kind}-{order['ORDER_NO']}",
        "tranDate": order["ORDER_DATE"],
        "location": {"externalId": f"WH-{order['FROM_WHSE']}"},
    }
    items = []
    for line in order["lines"]:
        item = {"item": {"externalId": line["ITEM_NO"]}, "quantity": int(line["QTY"]), "line": int(line["LINE_NO"])}
        if kind == "SO":
            item["rate"] = float(line["PRICE"])
        items.append(item)
    if kind == "SO":
        payload["entity"] = {"externalId": f"CUST-{order['CUSTOMER_NO']}"}
        record = "salesOrder"
    elif kind == "TO":
        if not order["TO_WHSE"] or order["TO_WHSE"] == order["FROM_WHSE"]:
            raise ValueError(f"Transfer order {order['ORDER_NO']} needs a different destination warehouse")
        payload["transferLocation"] = {"externalId": f"WH-{order['TO_WHSE']}"}
        record = "transferOrder"
    else:
        raise ValueError(f"Unknown order type {kind}")
    payload["item"] = {"items": items}
    if order["STATUS"] == "C":
        payload["status"] = "closed"
    return {"record": record, "payload": payload}


def plan(text: str, last_state: dict[str, str]) -> dict:
    orders = group_orders(parse_records(text, load_layout()))
    actions, new_state = [], {}
    for order_no, order in orders.items():
        fp = fingerprint(order)
        new_state[order_no] = fp
        previous = last_state.get(order_no)
        if previous == fp:
            actions.append({"orderNo": order_no, "action": "SKIP"})
            continue
        ns = to_netsuite(order)
        if previous is None and order["STATUS"] == "C":
            actions.append({"orderNo": order_no, "action": "SKIP", "reason": "cancelled before first sync"})
            continue
        actions.append({
            "orderNo": order_no,
            "action": "CREATE" if previous is None else "UPDATE",
            "method": "PUT",  # upsert by externalId: a retry can never create a duplicate
            "path": f"/record/v1/{ns['record']}/eid:{ns['payload']['externalId']}",
            "body": ns["payload"],
        })
    return {"actions": actions, "state": new_state}


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    state = json.loads(Path(argv[2]).read_text()) if len(argv) == 3 else {}
    try:
        result = plan(Path(argv[1]).read_text(), state)
    except (LayoutError, ValueError) as exc:
        print(json.dumps({"rejected": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
