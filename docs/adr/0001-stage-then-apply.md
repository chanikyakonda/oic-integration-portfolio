# ADR-0001: Stage, then apply (no direct public-API calls from OIC)

**Status:** Accepted

## Context

OIC can call EBS PL/SQL APIs such as `ASO_QUOTE_PUB.Create_Quote` directly through the DB adapter. Those APIs take nested record and table types, need `FND_GLOBAL.APPS_INITIALIZE`, and return errors through the FND message stack.

## Decision

OIC inserts the inbound message into `XX_INT_QUOTE_STG` and calls one wrapper procedure, `XX_INT_QUOTE_PKG.PROCESS`. The wrapper validates, initializes the apps context, builds the API record types, calls the public API, and writes the result back to the staging row.

## Consequences

- ✅ Mapping in OIC stays flat and simple.
- ✅ Failed rows can be fixed and reprocessed in the database without the source resending.
- ✅ Full audit trail of every inbound message.
- ✅ The integration user needs execute on one package, not broad APPS access.
- ❌ Extra custom schema objects to maintain and patch-test.
- ❌ Two places to look when debugging (OIC instance + staging row). Mitigated by storing `oic_instance_id` on the row.
