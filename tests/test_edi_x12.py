import json
from datetime import datetime
from pathlib import Path

import pytest

from tools.edi_x12 import EnvelopeError, parse, process

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = (ROOT / "edi-x12-erp/samples/850-purchase-order.edi").read_text()
NOW = datetime(2026, 1, 1, 12, 0)


def test_sample_maps_to_expected_order():
    result = process(SAMPLE, now=NOW)
    expected = json.loads((ROOT / "edi-x12-erp/samples/850-mapped-sales-order.json").read_text())
    assert result["rejected"] == {}
    assert result["orders"] == [expected]


def test_order_total_is_sum_of_lines():
    order = process(SAMPLE, now=NOW)["orders"][0]
    assert order["orderTotal"] == 768.5


def test_delimiters_read_from_isa_not_hard_coded():
    alt = SAMPLE.replace("*", "|").replace("~", "\n").replace("|>\n", "|^\n")
    ic = parse(alt)
    assert (ic.element_sep, ic.component_sep, ic.segment_term) == ("|", "^", "\n")
    assert process(alt, now=NOW)["orders"][0]["customerPoNumber"] == "PO-48213"


def test_ack_accepts_clean_file():
    ack = process(SAMPLE, now=NOW)["ack997"]
    assert "AK5*A~" in ack and "AK9*A*1*1*1~" in ack
    assert "*ZZ*SELLERCO       *ZZ*BUYERCO        *" in ack  # sender and receiver swapped


def test_ack_se_count_matches_segments():
    ack = process(SAMPLE, now=NOW)["ack997"]
    segs = [s for s in ack.split("~") if s]
    st, se = next(i for i, s in enumerate(segs) if s.startswith("ST*")), next(
        i for i, s in enumerate(segs) if s.startswith("SE*")
    )
    assert int(segs[se].split("*")[1]) == se - st + 1


def test_wrong_se_count_rejects_set_in_997():
    bad = SAMPLE.replace("SE*11*0001", "SE*9*0001")
    result = process(bad, now=NOW)
    assert result["orders"] == []
    assert "0001" in result["rejected"]
    assert "AK5*R~" in result["ack997"]


def test_ctt_line_count_mismatch_rejects_set():
    bad = SAMPLE.replace("CTT*3", "CTT*4")
    result = process(bad, now=NOW)
    assert result["orders"] == []
    assert "CTT01" in result["rejected"]["0001"][0]


@pytest.mark.parametrize(
    "old,new",
    [
        ("IEA*1*000000905", "IEA*1*000000999"),  # control number mismatch
        ("GE*1*905", "GE*2*905"),  # wrong transaction count
        ("IEA*1*", "IEA*2*"),  # wrong group count
    ],
)
def test_envelope_errors_reject_whole_interchange(old, new):
    with pytest.raises(EnvelopeError):
        parse(SAMPLE.replace(old, new))


def test_not_an_interchange():
    with pytest.raises(EnvelopeError):
        parse("hello world")
