"""Validate a partner catalog CSV before it is staged into EBS.

Same rules as the OIC catalog-sync integration (oic/catalog-sync/README.md):
a bad header rejects the whole file; bad rows are reported and skipped.

Usage:
    python tools/validate_catalog.py oic/catalog-sync/samples/catalog-sample.csv
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_HEADER = ["ITEM_NUMBER", "DESCRIPTION", "PRICE", "INVENTORY_QTY"]
ITEM_PATTERN = re.compile(r"^[A-Z]{3}-[0-9]{4}$")
MAX_DESCRIPTION = 240


class FileRejected(ValueError):
    """Whole-file rejection (header or encoding problem)."""


@dataclass
class Result:
    valid_rows: list[dict] = field(default_factory=list)
    row_errors: list[dict] = field(default_factory=list)

    @property
    def summary(self) -> dict:
        return {"valid": len(self.valid_rows), "rejected": len(self.row_errors), "errors": self.row_errors}


def validate(text: str) -> Result:
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        raise FileRejected("File is empty") from None
    if header != EXPECTED_HEADER:
        raise FileRejected(f"Unexpected header {header}; expected {EXPECTED_HEADER}")

    result, seen = Result(), set()
    for line_no, raw in enumerate(reader, start=2):
        if not any(cell.strip() for cell in raw):
            continue
        problems = []
        if len(raw) != len(EXPECTED_HEADER):
            result.row_errors.append({"line": line_no, "errors": [f"expected 4 columns, got {len(raw)}"]})
            continue
        item, desc, price, qty = (c.strip() for c in raw)

        if not ITEM_PATTERN.match(item):
            problems.append(f"ITEM_NUMBER '{item}' must match AAA-9999")
        elif item in seen:
            problems.append(f"ITEM_NUMBER '{item}' is duplicated in file")
        if not desc:
            problems.append("DESCRIPTION is required")
        elif len(desc) > MAX_DESCRIPTION:
            problems.append(f"DESCRIPTION longer than {MAX_DESCRIPTION} chars")
        try:
            if Decimal(price) < 0:
                problems.append("PRICE must be >= 0")
        except InvalidOperation:
            problems.append(f"PRICE '{price}' is not a number")
        if not qty.isdigit():
            problems.append(f"INVENTORY_QTY '{qty}' must be a whole number >= 0")

        if problems:
            result.row_errors.append({"line": line_no, "item": item, "errors": problems})
        else:
            seen.add(item)
            result.valid_rows.append(
                {"item_number": item, "description": desc, "price": str(Decimal(price)), "inventory_qty": int(qty)}
            )
    return result


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        result = validate(Path(argv[1]).read_text(encoding="utf-8-sig"))
    except FileRejected as exc:
        print(json.dumps({"status": "FILE_REJECTED", "reason": str(exc)}, indent=2))
        return 1
    print(json.dumps(result.summary, indent=2))
    return 0 if not result.row_errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
