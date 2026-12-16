# Error Handling and Reprocessing Framework

Most integration failures are boring. The goal is to make them **visible, classified, and fixable without a developer**.

## 1. Fault taxonomy

| Class | Examples | Handling |
|---|---|---|
| **Transient** | HTTP 429/502/503/504, agent timeout, DB lock | Auto-retry with exponential backoff (2s, 4s, 8s), then error hospital |
| **Business** | Unknown item, inactive customer, closed period | No retry. Log with readable message, notify the data owner, reprocess after fix |
| **Contract** | Schema violation, missing required field | No retry. Reject to sender with `400` and field-level errors |
| **System** | Bad credentials, expired certificate, endpoint gone | Page on-call. Pause schedule |

## 2. Flow

```mermaid
flowchart TD
    A[Integration step fails] --> B{Scope fault handler}
    B --> C[Classify fault]
    C -->|Transient| D{Retries left?}
    D -->|Yes| E[Wait 2^n s] --> A
    D -->|No| F[Log to XX_INT_ERRORS]
    C -->|Business / Contract| F
    C -->|System| G[Alert on-call + pause schedule] --> F
    F --> H[Notify owner with business key]
    H --> I[Ops fixes data]
    I --> J[Reprocess: set status = RETRY]
    J --> K[Scheduled reprocessor picks up row] --> A
```

## 3. Central error table

Defined in [`plsql/ddl/xx_int_tables.sql`](../plsql/ddl/xx_int_tables.sql):

| Column | Purpose |
|---|---|
| `error_id` | Surrogate key |
| `integration_code` | e.g. `SF_OPP_TO_QUOTE` |
| `business_key` | e.g. opportunity ID, file name, person number |
| `oic_instance_id` | Jump straight to the OIC tracking instance |
| `fault_class` | `TRANSIENT` / `BUSINESS` / `CONTRACT` / `SYSTEM` |
| `error_message` | Human-readable, not a stack trace |
| `payload` | CLOB of the inbound message for reprocessing |
| `status` | `NEW` → `RETRY` → `RESOLVED` / `IGNORED` |
| `retry_count` | Guards against infinite reprocessing |

## 4. Rules

- **Never swallow a fault.** Every catch either rethrows or logs.
- **Never log secrets.** Payloads are masked for fields tagged sensitive before insert.
- **Idempotent reprocessing.** A reprocessed message hits the same de-dup check as a new one.
- **Bounded retries.** `retry_count` caps manual reprocessing at 5 to stop poison messages looping.

## 5. Reference implementation

- PL/SQL: [`plsql/packages/xx_int_error_pkg.pkb`](../plsql/packages/xx_int_error_pkg.pkb)
- Python (retry and classification logic, unit-tested): [`tools/retry.py`](../tools/retry.py)
