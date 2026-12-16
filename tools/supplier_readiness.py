"""Supplier-site load readiness for Oracle Fusion ERP: validate, resolve IDs, and build an FBDI-style import file.

Reference implementation of fusion-supplier-import/README.md. Before anything is uploaded:
    1. Every row is checked against field rules (required fields, country, postal code, site flags).
    2. Each supplier must already exist (from a BI Publisher extract of existing suppliers).
    3. Each site is resolved against existing sites by supplier + procurement BU + site code:
       no match -> CREATE, exactly one -> UPDATE with its site ID, more than one -> blocked as ambiguous.
    4. Only ready rows go into the import file; a readiness report explains everything else.

Usage:
    python tools/supplier_readiness.py fusion-supplier-import/samples
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REQUIRED = [
    "SUPPLIER_NUMBER", "PROCUREMENT_BU", "SITE_CODE", "ADDRESS_LINE1", "CITY", "COUNTRY",
    "PAY_SITE_FLAG", "PURCHASING_SITE_FLAG",
]
COUNTRIES = {"US", "CA", "MX", "GB", "DE", "IN"}
US_POSTAL = re.compile(r"^\d{5}(-\d{4})?$")
SITE_CODE_MAX = 15  # naming standard used for this load
IMPORT_COLUMNS = [
    "IMPORT_ACTION", "VENDOR_NAME", "VENDOR_SITE_CODE", "PROCUREMENT_BUSINESS_UNIT_NAME",
    "ADDRESS_LINE1", "CITY", "STATE", "POSTAL_CODE", "COUNTRY",
    "PAY_SITE_FLAG", "PURCHASING_SITE_FLAG", "VENDOR_SITE_ID",
]


def read_csv(text: str) -> list[dict]:
    return [{k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(io.StringIO(text))]


def field_errors(row: dict) -> list[str]:
    errors = [f"{col} is required" for col in REQUIRED if not row.get(col)]
    country = row.get("COUNTRY", "")
    if country and country not in COUNTRIES:
        errors.append(f"COUNTRY '{country}' is not a supported ISO code")
    if country == "US":
        if not row.get("STATE"):
            errors.append("STATE is required for US addresses")
        if not US_POSTAL.match(row.get("POSTAL_CODE", "")):
            errors.append("POSTAL_CODE must be 5 or 9 digits for US addresses")
    flags = [row.get("PAY_SITE_FLAG", ""), row.get("PURCHASING_SITE_FLAG", "")]
    if any(f and f not in {"Y", "N"} for f in flags):
        errors.append("Site flags must be Y or N")
    elif flags == ["N", "N"]:
        errors.append("A site must be a pay site, a purchasing site, or both")
    if len(row.get("SITE_CODE", "")) > SITE_CODE_MAX:
        errors.append(f"SITE_CODE longer than {SITE_CODE_MAX} characters")
    return errors


def assess(new_sites: list[dict], suppliers: list[dict], existing_sites: list[dict]) -> dict:
    supplier_names = {s["SUPPLIER_NUMBER"]: s["SUPPLIER_NAME"] for s in suppliers}
    site_ids: dict[tuple, list[str]] = defaultdict(list)
    for s in existing_sites:
        site_ids[(s["SUPPLIER_NUMBER"], s["PROCUREMENT_BU"], s["SITE_CODE"].upper())].append(s["VENDOR_SITE_ID"])

    key_of = [(r.get("SUPPLIER_NUMBER"), r.get("PROCUREMENT_BU"), r.get("SITE_CODE", "").upper()) for r in new_sites]
    dup_keys = {k for k, n in Counter(key_of).items() if n > 1}

    ready, blocked = [], []
    for row_no, (row, key) in enumerate(zip(new_sites, key_of, strict=True), start=2):
        errors = field_errors(row)
        if key in dup_keys:
            errors.append("Duplicate supplier + BU + site code in this file")
        name = supplier_names.get(row.get("SUPPLIER_NUMBER", ""))
        if row.get("SUPPLIER_NUMBER") and name is None:
            errors.append("Supplier not found in Fusion; load the supplier header first")
        matches = site_ids.get(key, [])
        if len(matches) > 1:
            errors.append(f"Ambiguous: {len(matches)} existing sites match ({', '.join(matches)})")
        if errors:
            blocked.append({"row": row_no, "key": "/".join(key), "errors": errors})
            continue
        ready.append({
            "IMPORT_ACTION": "UPDATE" if matches else "CREATE",
            "VENDOR_NAME": name,
            "VENDOR_SITE_CODE": row["SITE_CODE"].upper(),
            "PROCUREMENT_BUSINESS_UNIT_NAME": row["PROCUREMENT_BU"],
            "ADDRESS_LINE1": row["ADDRESS_LINE1"],
            "CITY": row["CITY"],
            "STATE": row.get("STATE", ""),
            "POSTAL_CODE": row.get("POSTAL_CODE", ""),
            "COUNTRY": row["COUNTRY"],
            "PAY_SITE_FLAG": row["PAY_SITE_FLAG"],
            "PURCHASING_SITE_FLAG": row["PURCHASING_SITE_FLAG"],
            "VENDOR_SITE_ID": matches[0] if matches else "",
        })

    total = len(new_sites)
    actions = Counter(r["IMPORT_ACTION"] for r in ready)
    return {
        "summary": {
            "rows": total,
            "ready": len(ready),
            "blocked": len(blocked),
            "readyPercent": round(100 * len(ready) / total, 1) if total else 0.0,
            "creates": actions["CREATE"],
            "updates": actions["UPDATE"],
        },
        "blocked": blocked,
        "ready": ready,
    }


def to_import_csv(ready: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=IMPORT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(ready)
    return buf.getvalue()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    folder = Path(argv[1])
    result = assess(
        read_csv((folder / "new-supplier-sites.csv").read_text()),
        read_csv((folder / "existing-suppliers.csv").read_text()),
        read_csv((folder / "existing-supplier-sites.csv").read_text()),
    )
    print(json.dumps({"summary": result["summary"], "blocked": result["blocked"]}, indent=2))
    print("\n--- import file ---")
    print(to_import_csv(result["ready"]), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
