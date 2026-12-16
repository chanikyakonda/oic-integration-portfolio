import csv
import io
from pathlib import Path

import pytest

from tools.supplier_readiness import IMPORT_COLUMNS, assess, field_errors, read_csv, to_import_csv

SAMPLES = Path(__file__).resolve().parent.parent / "fusion-supplier-import/samples"


def load(name: str) -> list[dict]:
    return read_csv((SAMPLES / name).read_text())


@pytest.fixture
def result():
    return assess(load("new-supplier-sites.csv"), load("existing-suppliers.csv"), load("existing-supplier-sites.csv"))


def test_summary(result):
    assert result["summary"] == {
        "rows": 7, "ready": 3, "blocked": 4, "readyPercent": 42.9, "creates": 2, "updates": 1,
    }


def test_existing_site_becomes_update_with_its_id(result):
    update = next(r for r in result["ready"] if r["IMPORT_ACTION"] == "UPDATE")
    assert (update["VENDOR_SITE_CODE"], update["VENDOR_SITE_ID"]) == ("DALLAS-PAY", "300000501")


def test_site_code_match_is_case_insensitive(result):
    assert any(r["VENDOR_SITE_CODE"] == "DALLAS-PAY" and r["IMPORT_ACTION"] == "UPDATE" for r in result["ready"])


def test_blocked_reasons(result):
    reasons = {b["key"]: b["errors"][0] for b in result["blocked"]}
    assert "Supplier not found" in reasons["S10099/US Operations/MAIN"]
    assert "POSTAL_CODE" in reasons["S10022/US Operations/PORTLAND"]
    assert reasons["S10023/US Operations/MAIN"].startswith("Ambiguous: 2 existing sites")
    assert "pay site" in reasons["S10022/US Operations/RENO"]


def test_duplicate_rows_in_file_are_both_blocked():
    rows = load("new-supplier-sites.csv")[:2]
    rows.append(dict(rows[1]))
    out = assess(rows, load("existing-suppliers.csv"), load("existing-supplier-sites.csv"))
    dup = [b for b in out["blocked"] if any("Duplicate" in e for e in b["errors"])]
    assert len(dup) == 2


def test_non_us_address_skips_us_postal_rule():
    row = load("new-supplier-sites.csv")[2]  # Toronto, Canadian postal code
    assert field_errors(row) == []


@pytest.mark.parametrize(
    "change,message",
    [
        ({"COUNTRY": "XX"}, "COUNTRY"),
        ({"PAY_SITE_FLAG": "Yes"}, "Y or N"),
        ({"SITE_CODE": "A" * 16}, "longer than 15"),
        ({"CITY": ""}, "CITY is required"),
    ],
)
def test_field_rules(change, message):
    row = {**load("new-supplier-sites.csv")[1], **change}
    assert any(message in e for e in field_errors(row))


def test_import_file_has_expected_columns_and_only_ready_rows(result):
    rows = list(csv.DictReader(io.StringIO(to_import_csv(result["ready"]))))
    assert list(rows[0]) == IMPORT_COLUMNS
    assert len(rows) == 3
