# ADR-0002: Asynchronous acknowledgement for quote creation

**Status:** Accepted

## Context

Creating a quote in EBS (pricing, tax, validation) can take longer than a Salesforce callout should wait. Timeouts there leave the user unsure whether a quote exists, and retries create duplicates.

## Decision

1. Salesforce calls OIC. OIC validates the contract, stages the message, and returns **`202 Accepted`** with a `correlationId`.
2. EBS processing continues asynchronously.
3. A second integration updates the Salesforce Opportunity with the quote number and status (`CREATED` or `FAILED` with a readable reason).
4. Duplicate submissions (same `opportunityId` + `version`) return the existing `correlationId` instead of creating a second quote.

## Consequences

- ✅ No user-facing timeouts.
- ✅ Retries from Salesforce are safe (idempotent).
- ✅ Failures are visible on the Opportunity record, not only in OIC.
- ❌ Salesforce needs a status field and must handle an eventual update.
