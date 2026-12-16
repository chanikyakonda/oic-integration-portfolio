"""Parse an X12 interchange, map 850 purchase orders to an ERP sales order, and build a 997 acknowledgement.

Reference implementation of the rules in edi-x12-erp/README.md:
- Delimiters are read from the ISA header, never hard-coded.
- Envelope counts and control numbers (ISA/IEA, GS/GE, ST/SE) are checked before any mapping.
- A transaction set that fails validation is rejected in the 997 (AK5*R) and never reaches the ERP.

Usage:
    python tools/edi_x12.py edi-x12-erp/samples/850-purchase-order.edi
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path


class EnvelopeError(ValueError):
    """Interchange-level problem: the whole file is rejected (TA1 territory)."""


@dataclass
class Segment:
    tag: str
    elements: list[str]

    def get(self, pos: int, default: str = "") -> str:
        """1-based element access, matching X12 notation (BEG03 -> get(3))."""
        return self.elements[pos - 1] if 0 < pos <= len(self.elements) else default


@dataclass
class Transaction:
    set_id: str
    control_number: str
    segments: list[Segment]
    errors: list[str] = field(default_factory=list)


@dataclass
class Group:
    functional_id: str
    control_number: str
    version: str
    transactions: list[Transaction]


@dataclass
class Interchange:
    sender: str
    receiver: str
    control_number: str
    element_sep: str
    segment_term: str
    component_sep: str
    groups: list[Group]


def _read_delimiters(text: str) -> tuple[str, str, str]:
    if not text.startswith("ISA") or len(text) < 106:
        raise EnvelopeError("File does not start with a valid ISA segment")
    element_sep = text[3]
    seen = 0
    for i, ch in enumerate(text):
        if ch == element_sep:
            seen += 1
            if seen == 16:
                component_sep = text[i + 1]
                segment_term = text[i + 2]
                return element_sep, segment_term, component_sep
    raise EnvelopeError("ISA segment has fewer than 16 elements")


def parse(text: str) -> Interchange:
    text = text.strip()
    element_sep, segment_term, component_sep = _read_delimiters(text)
    raw = [s.strip() for s in text.split(segment_term) if s.strip()]
    segments = [Segment(parts[0], parts[1:]) for parts in (s.split(element_sep) for s in raw)]

    isa, iea = segments[0], segments[-1]
    if iea.tag != "IEA":
        raise EnvelopeError("Missing IEA trailer")
    if iea.get(2) != isa.get(13):
        raise EnvelopeError(f"IEA02 {iea.get(2)} does not match ISA13 {isa.get(13)}")

    groups: list[Group] = []
    group: Group | None = None
    txn: Transaction | None = None
    for seg in segments[1:-1]:
        if seg.tag == "GS":
            group = Group(seg.get(1), seg.get(6), seg.get(8), [])
        elif seg.tag == "GE":
            if group is None:
                raise EnvelopeError("GE without GS")
            if seg.get(2) != group.control_number:
                raise EnvelopeError(f"GE02 {seg.get(2)} does not match GS06 {group.control_number}")
            if int(seg.get(1)) != len(group.transactions):
                raise EnvelopeError(f"GE01 says {seg.get(1)} transactions, found {len(group.transactions)}")
            groups.append(group)
            group = None
        elif seg.tag == "ST":
            txn = Transaction(seg.get(1), seg.get(2), [seg])
        elif seg.tag == "SE":
            if txn is None or group is None:
                raise EnvelopeError("SE without ST/GS")
            txn.segments.append(seg)
            if seg.get(2) != txn.control_number:
                txn.errors.append(f"SE02 {seg.get(2)} does not match ST02 {txn.control_number}")
            if int(seg.get(1)) != len(txn.segments):
                txn.errors.append(f"SE01 says {seg.get(1)} segments, found {len(txn.segments)}")
            group.transactions.append(txn)
            txn = None
        elif txn is not None:
            txn.segments.append(seg)

    if int(iea.get(1)) != len(groups):
        raise EnvelopeError(f"IEA01 says {iea.get(1)} groups, found {len(groups)}")

    return Interchange(
        sender=isa.get(6).strip(),
        receiver=isa.get(8).strip(),
        control_number=isa.get(13),
        element_sep=element_sep,
        segment_term=segment_term,
        component_sep=component_sep,
        groups=groups,
    )


def map_850(txn: Transaction, partner_id: str) -> dict:
    """Map one 850 transaction set to the ERP sales order contract (schemas/edi-850-sales-order.schema.json)."""
    if txn.set_id != "850":
        raise ValueError(f"Expected 850, got {txn.set_id}")

    order: dict = {"partnerId": partner_id, "lines": []}  # header keys are added in segment order
    line_count_declared = None
    for seg in txn.segments:
        if seg.tag == "BEG":
            order["customerPoNumber"] = seg.get(3)
            order["orderType"] = {"SA": "STANDARD", "DS": "DROP_SHIP"}.get(seg.get(2), "STANDARD")
            order["orderDate"] = datetime.strptime(seg.get(5), "%Y%m%d").date().isoformat()
        elif seg.tag == "DTM" and seg.get(1) == "002":
            order["requestedDeliveryDate"] = datetime.strptime(seg.get(2), "%Y%m%d").date().isoformat()
        elif seg.tag == "N1" and seg.get(1) == "ST":
            order["shipTo"] = {"name": seg.get(2), "locationCode": seg.get(4)}
        elif seg.tag == "N3" and "shipTo" in order:
            order["shipTo"]["address1"] = seg.get(1)
        elif seg.tag == "N4" and "shipTo" in order:
            order["shipTo"].update({"city": seg.get(1), "state": seg.get(2), "postalCode": seg.get(3)})
        elif seg.tag == "PO1":
            ids = {seg.get(i): seg.get(i + 1) for i in range(6, len(seg.elements), 2) if seg.get(i)}
            qty, price = Decimal(seg.get(2)), Decimal(seg.get(4))
            order["lines"].append({
                "lineNumber": int(seg.get(1)),
                "buyerItem": ids.get("BP"),
                "vendorItem": ids.get("VP"),
                "quantity": float(qty),
                "uom": seg.get(3),
                "unitPrice": float(price),
                "lineAmount": float(qty * price),
            })
        elif seg.tag == "CTT":
            line_count_declared = int(seg.get(1))

    if line_count_declared is not None and line_count_declared != len(order["lines"]):
        raise ValueError(f"CTT01 says {line_count_declared} lines, found {len(order['lines'])}")
    lines = order.pop("lines")
    order["orderTotal"] = float(sum(Decimal(str(line["lineAmount"])) for line in lines))
    order["lines"] = lines
    return order


def build_997(ic: Interchange, rejected: set[str], now: datetime, control_number: str = "000000001") -> str:
    """Functional acknowledgement: AK5*A per accepted transaction, AK5*R per rejected one."""
    e, t = ic.element_sep, ic.segment_term
    sets: list[list[str]] = []
    for n_set, group in enumerate(ic.groups, start=1):
        ctl = f"{n_set:04d}"
        seg: list[list[str]] = [["ST", "997", ctl], ["AK1", group.functional_id, group.control_number]]
        for txn in group.transactions:
            seg.append(["AK2", txn.set_id, txn.control_number])
            seg.append(["AK5", "R" if txn.control_number in rejected else "A"])
        accepted = sum(1 for txn in group.transactions if txn.control_number not in rejected)
        n = len(group.transactions)
        status = "A" if accepted == n else ("R" if accepted == 0 else "P")
        seg.append(["AK9", status, str(n), str(n), str(accepted)])
        seg.append(["SE", str(len(seg) + 1), ctl])
        sets.extend(seg)

    isa = [
        "ISA", "00", " " * 10, "00", " " * 10,
        "ZZ", ic.receiver.ljust(15), "ZZ", ic.sender.ljust(15),
        now.strftime("%y%m%d"), now.strftime("%H%M"), "U", "00401", control_number, "0", "P", ic.component_sep,
    ]
    gs = ["GS", "FA", ic.receiver, ic.sender, now.strftime("%Y%m%d"), now.strftime("%H%M"), "1", "X", "004010"]
    body = [isa, gs, *sets, ["GE", str(len(ic.groups)), "1"], ["IEA", "1", control_number]]
    return "".join(e.join(seg) + t for seg in body)


def process(text: str, now: datetime | None = None) -> dict:
    ic = parse(text)
    orders, rejected = [], {}
    for group in ic.groups:
        for txn in group.transactions:
            if txn.errors:
                rejected[txn.control_number] = txn.errors
                continue
            try:
                orders.append(map_850(txn, ic.sender))
            except ValueError as exc:
                rejected[txn.control_number] = [str(exc)]
    ack = build_997(ic, set(rejected), now or datetime.now())
    return {"orders": orders, "rejected": rejected, "ack997": ack}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        result = process(Path(argv[1]).read_text(), now=datetime(2026, 1, 1, 12, 0))
    except EnvelopeError as exc:
        print(json.dumps({"interchangeRejected": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 1 if result["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
