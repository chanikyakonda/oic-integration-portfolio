# Salesforce ↔ Oracle EBS Integrations

Three flows, all built on OIC, all following [stage-then-apply](../docs/adr/0001-stage-then-apply.md).

---

## Flow 1 — Salesforce Opportunity → EBS Quote (ASO)

**Trigger:** Sales rep clicks *Create Quote* on an Opportunity.
**Pattern:** Real-time REST, async acknowledgement ([ADR-0002](../docs/adr/0002-async-acknowledgement.md)).

```mermaid
sequenceDiagram
    autonumber
    participant SF as Salesforce
    participant OIC as OIC (SF_OPP_TO_QUOTE)
    participant STG as EBS XX_INT_QUOTE_STG
    participant PKG as XX_INT_QUOTE_PKG
    participant ASO as ASO_QUOTE_PUB

    SF->>OIC: POST /quotes (opportunity JSON, OAuth2)
    OIC->>OIC: Validate against JSON Schema
    alt contract invalid
        OIC-->>SF: 400 + field errors
    end
    OIC->>STG: Insert row (dedup on opportunityId + version)
    OIC-->>SF: 202 Accepted {correlationId}
    OIC->>PKG: PROCESS(stg_id) via Agent
    PKG->>PKG: Resolve customer, items, price list (lookups)
    PKG->>ASO: Create_Quote(header, lines)
    ASO-->>PKG: quote_number / FND messages
    PKG->>STG: status = CREATED | FAILED
    OIC->>SF: PATCH Opportunity (Quote_Number__c, Quote_Status__c)
```

| Artifact | File |
|---|---|
| Field mapping | [mappings/opportunity-to-quote.csv](mappings/opportunity-to-quote.csv) |
| Request | [samples/opportunity-to-quote-request.json](samples/opportunity-to-quote-request.json) |
| Acknowledgement | [samples/quote-ack-response.json](samples/quote-ack-response.json) |
| Final result | [samples/quote-response.json](samples/quote-response.json) |
| Validation error | [samples/quote-error-response.json](samples/quote-error-response.json) |
| Contract | [../schemas/opportunity-to-quote-request.schema.json](../schemas/opportunity-to-quote-request.schema.json) |
| Mapping logic (tested) | [../tools/transform_opportunity.py](../tools/transform_opportunity.py) |
| PL/SQL wrapper | [../plsql/packages/xx_int_quote_pkg.pkb](../plsql/packages/xx_int_quote_pkg.pkb) |

**Key design points**
- Salesforce IDs are cross-referenced to EBS `CUST_ACCOUNT_ID` / `INVENTORY_ITEM_ID` through lookups, not hard-coded.
- Line totals are recomputed in the integration and compared with the Salesforce amount. A mismatch is a business fault, not a silent override.
- The quote number is written back to Salesforce, so reps never need EBS access.

---

## Flow 2 — EBS → Salesforce Order and Shipment Status

**Trigger:** Scheduled every 15 minutes.
**Pattern:** Delta extraction with a high-water mark, Salesforce Composite API.

```mermaid
sequenceDiagram
    autonumber
    participant SCH as OIC schedule
    participant EBS as EBS (OE/WSH views)
    participant SF as Salesforce Composite API
    SCH->>EBS: SELECT changes WHERE last_update_date > :last_run
    EBS-->>SCH: Order / delivery rows
    loop batches of 25 (Composite API limit)
        SCH->>SF: PATCH Order__c by External_Id__c (upsert)
        SF-->>SCH: per-record results
    end
    SCH->>SCH: Save new high-water mark only if batch succeeded
```

- Upsert by external ID makes reruns safe.
- Partial failures in a Composite response are logged per record, so one bad record does not block the batch.
- Sample: [samples/order-status-update.json](samples/order-status-update.json)

---

## Flow 3 — SFCC → EBS Order Import

**Trigger:** Order placed on the storefront.
**Pattern:** Real-time REST into `OE_HEADERS_IFACE_ALL` / `OE_LINES_IFACE_ALL` via staging, followed by Order Import.

- Web order number is stored as `ORIG_SYS_DOCUMENT_REF` for idempotency and traceability.
- Payment tokens are never stored in EBS. Only the authorization reference passes through.
- Tax is recalculated in EBS. Differences above a tolerance raise a business fault for review.
