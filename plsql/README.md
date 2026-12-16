# PL/SQL Integration Framework (Oracle EBS R12)

The database side of [stage-then-apply](../docs/adr/0001-stage-then-apply.md).

| File | What it does |
|---|---|
| [ddl/xx_int_tables.sql](ddl/xx_int_tables.sql) | Quote staging table (with idempotency key) and central error hospital |
| [packages/xx_int_error_pkg.pks](packages/xx_int_error_pkg.pks) / [.pkb](packages/xx_int_error_pkg.pkb) | Autonomous error logging, bounded retry, FND message flattening |
| [packages/xx_int_quote_pkg.pks](packages/xx_int_quote_pkg.pks) / [.pkb](packages/xx_int_quote_pkg.pkb) | Wrapper: lock row → resolve lookups → `ASO_QUOTE_PUB.Create_Quote` → write result |

## Patterns worth noticing

- **`UNIQUE (source_ref, source_version)`** makes resubmissions from Salesforce safe.
- **`FOR UPDATE NOWAIT` on `status IN ('NEW','RETRY')`** stops two OIC instances processing the same row.
- **`PRAGMA AUTONOMOUS_TRANSACTION`** in the error logger keeps the error record even when the business transaction rolls back.
- **`JSON_TABLE`** reads lines straight from the stored payload, so the staging table stays one row per message.
- **FND message stack → readable text**, so ops see "Item XYZ-2002 is not orderable", not `ORA-20001`.
- **`DBMS_UTILITY.format_error_backtrace`** logged for system faults, with the line number.

> `xx_int_env_pkg` and `xx_int_lookup_pkg` (apps context and cross-reference lookups) are referenced but not included. They are thin wrappers over `FND_GLOBAL.APPS_INITIALIZE` and lookup tables.
