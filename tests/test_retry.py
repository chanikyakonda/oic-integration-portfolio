import pytest

from tools.retry import FaultClass, IntegrationFault, backoff_delays, call_with_retry, classify


@pytest.mark.parametrize(
    "status, expected",
    [(429, FaultClass.TRANSIENT), (503, FaultClass.TRANSIENT), (401, FaultClass.SYSTEM),
     (400, FaultClass.CONTRACT), (409, FaultClass.BUSINESS), (None, FaultClass.BUSINESS)],
)
def test_classify(status, expected):
    assert classify(status) is expected


def test_backoff_is_exponential():
    assert backoff_delays(3, 2) == [2, 4, 8]


def test_transient_fault_retried_then_succeeds():
    calls, sleeps = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise IntegrationFault("busy", http_status=503)
        return "ok"

    assert call_with_retry(flaky, sleep=sleeps.append) == "ok"
    assert sleeps == [2, 4]


def test_transient_fault_gives_up_after_retries():
    sleeps = []

    def always_busy():
        raise IntegrationFault("busy", http_status=429)

    with pytest.raises(IntegrationFault):
        call_with_retry(always_busy, retries=3, sleep=sleeps.append)
    assert sleeps == [2, 4, 8]


@pytest.mark.parametrize("status", [400, 401, 409])
def test_non_transient_fault_not_retried(status):
    sleeps = []

    def fails():
        raise IntegrationFault("nope", http_status=status)

    with pytest.raises(IntegrationFault):
        call_with_retry(fails, sleep=sleeps.append)
    assert sleeps == []
