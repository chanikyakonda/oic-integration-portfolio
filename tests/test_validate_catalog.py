from pathlib import Path

import pytest

from tools.validate_catalog import FileRejected, validate

ROOT = Path(__file__).resolve().parent.parent
HEADER = "ITEM_NUMBER,DESCRIPTION,PRICE,INVENTORY_QTY\n"


def test_sample_file_is_clean():
    result = validate((ROOT / "oic/catalog-sync/samples/catalog-sample.csv").read_text())
    assert len(result.valid_rows) == 2
    assert result.row_errors == []


def test_bad_header_rejects_whole_file():
    with pytest.raises(FileRejected):
        validate("SKU,DESC,PRICE,QTY\nABC-1001,x,1,1\n")


def test_empty_file_rejected():
    with pytest.raises(FileRejected):
        validate("")


def test_bad_rows_reported_good_rows_kept():
    text = HEADER + "ABC-1001,Dock,10,1\nbad,Thing,-5,x\nXYZ-2002,Switch,20,3\n"
    result = validate(text)
    assert [r["item_number"] for r in result.valid_rows] == ["ABC-1001", "XYZ-2002"]
    assert result.row_errors[0]["line"] == 3
    assert len(result.row_errors[0]["errors"]) == 3


def test_duplicate_item_rejected():
    result = validate(HEADER + "ABC-1001,Dock,10,1\nABC-1001,Dock again,10,1\n")
    assert len(result.valid_rows) == 1
    assert "duplicated" in result.row_errors[0]["errors"][0]


def test_description_length_limit():
    result = validate(HEADER + f"ABC-1001,{'x' * 241},10,1\n")
    assert "longer than 240" in result.row_errors[0]["errors"][0]


def test_wrong_column_count():
    result = validate(HEADER + "ABC-1001,Dock,10\n")
    assert "expected 4 columns" in result.row_errors[0]["errors"][0]


def test_blank_lines_ignored():
    assert validate(HEADER + "\nABC-1001,Dock,10,1\n\n").summary["valid"] == 1
