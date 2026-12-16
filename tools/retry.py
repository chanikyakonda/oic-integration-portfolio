"""Fault classification and retry policy used by the error-handling framework.

Mirrors docs/error-handling-framework.md: transient faults retry with
exponential backoff; business, contract and system faults do not.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")

TRANSIENT_HTTP = {408, 429, 500, 502, 503, 504}
SYSTEM_HTTP = {401, 403, 404}
CONTRACT_HTTP = {400, 415, 422}


class FaultClass(StrEnum):
    TRANSIENT = "TRANSIENT"
    BUSINESS = "BUSINESS"
    CONTRACT = "CONTRACT"
    SYSTEM = "SYSTEM"


class IntegrationFault(Exception):
    def __init__(self, message: str, http_status: int | None = None, fault_class: FaultClass | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.fault_class = fault_class or classify(http_status)


def classify(http_status: int | None) -> FaultClass:
    if http_status in TRANSIENT_HTTP:
        return FaultClass.TRANSIENT
    if http_status in SYSTEM_HTTP:
        return FaultClass.SYSTEM
    if http_status in CONTRACT_HTTP:
        return FaultClass.CONTRACT
    return FaultClass.BUSINESS


def backoff_delays(retries: int = 3, base: float = 2.0) -> list[float]:
    """2s, 4s, 8s ... for retries=3, base=2."""
    return [base ** (n + 1) for n in range(retries)]


def call_with_retry(fn: Callable[[], T], retries: int = 3, base: float = 2.0,
                    sleep: Callable[[float], None] = time.sleep) -> T:
    """Run fn; retry only TRANSIENT faults, re-raise everything else immediately."""
    delays = backoff_delays(retries, base)
    for attempt in range(retries + 1):
        try:
            return fn()
        except IntegrationFault as fault:
            if fault.fault_class is not FaultClass.TRANSIENT or attempt == retries:
                raise
            sleep(delays[attempt])
    raise AssertionError("unreachable")
