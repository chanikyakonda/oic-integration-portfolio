import json
from decimal import Decimal
from pathlib import Path

import pytest

from tools.pos_sales import CONFIG_DIR, FileRejected, audit, build_journal, load_config, run

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = (ROOT / "pos-sales-erp/samples/store-sales-0104.csv").read_text()
HEADER = SAMPLE.splitlines()[0] + "\n"


def test_sample_posts_balanced_journal():
    out = run(SAMPLE, "dev")
    journal = out["journal"]
    assert journal["totals"] == {"debit": "75.62", "credit": "75.62"}
    assert journal["transactionsPosted"] == 4
    assert list(out["held"]) == ["R2-T2002"]


def test_out_of_balance_transaction_is_held_with_amounts():
    held = audit(SAMPLE).held["R2-T2002"]
    assert held == {"reason": "out of balance", "sales": "10.81", "tenders": "10.00"}


def test_refund_reduces_net_sales():
    lines = {line["memo"]: line for line in run(SAMPLE, "dev")["journal"]["lines"]}
    assert lines["Net sales"]["credit"] == "69.96"
    assert "CASH tenders" not in lines  # cash sale fully refunded in cash nets to zero


def test_gift_card_redemption_debits_liability_account():
    cfg = load_config("dev")
    lines = run(SAMPLE, "dev")["journal"]["lines"]
    gift = next(line for line in lines if line["memo"] == "GIFT_CARD tenders")
    assert gift["account"] == cfg["gl_accounts"]["tender_clearing"]["GIFT_CARD"]


def test_batch_id_is_stable_for_same_store_day():
    assert run(SAMPLE, "dev")["journal"]["batchId"] == run(SAMPLE, "test")["journal"]["batchId"]


def test_bad_header_rejects_file():
    with pytest.raises(FileRejected):
        audit("STORE,DATE\n0104,2026-12-14\n")


def test_mixed_store_days_rejected():
    text = HEADER + "0104,2026-12-14,R1,T1,ITEM,A,1,1.00,\n0105,2026-12-14,R1,T2,ITEM,A,1,1.00,\n"
    with pytest.raises(FileRejected):
        audit(text)


def test_invalid_line_holds_its_transaction_only():
    text = SAMPLE + "0104,2026-12-14,R3,T3001,ITEM,ABC-1001,1,abc,\n0104,2026-12-14,R3,T3001,TENDER,,,5.00,CASH\n"
    result = audit(text)
    assert result.row_errors[0]["errors"] == ["AMOUNT is not a number"]
    assert result.held["R3-T3001"]["reason"] == "contains invalid lines"
    assert len(result.balanced) == 4


def test_unknown_tender_type_fails_loudly():
    text = HEADER + "0104,2026-12-14,R1,T1,ITEM,A,1,1.00,\n0104,2026-12-14,R1,T1,TENDER,,,1.00,CRYPTO\n"
    with pytest.raises(ValueError, match="CRYPTO"):
        build_journal(audit(text), load_config("dev"))


def _keys(d: dict, prefix: str = "") -> set[str]:
    out = set()
    for k, v in d.items():
        out.add(prefix + k)
        if isinstance(v, dict):
            out |= _keys(v, prefix + k + ".")
    return out


def test_all_environments_define_the_same_settings():
    configs = {p.stem: json.loads(p.read_text()) for p in CONFIG_DIR.glob("*.json")}
    assert set(configs) == {"dev", "test", "prod"}
    reference = _keys(configs["prod"])
    for env, cfg in configs.items():
        assert _keys(cfg) == reference, env


def test_journal_debits_equal_credits_for_every_env():
    for env in ("dev", "test", "prod"):
        totals = run(SAMPLE, env)["journal"]["totals"]
        assert Decimal(totals["debit"]) == Decimal(totals["credit"])
