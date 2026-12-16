# OIC Pattern Catalog

Reusable patterns used across every flow in this repo.

| Pattern | When to use | Key OIC features | Used in |
|---|---|---|---|
| **Real-time REST orchestration** | User-facing, low latency | App-driven trigger, JSON schema, scope fault handler | [Opportunity → Quote](../salesforce-ebs/README.md) |
| **Async acknowledgement** | Downstream may be slow | Async trigger, callback integration, correlation ID | [ADR-0002](../docs/adr/0002-async-acknowledgement.md) |
| **Scheduled delta sync** | Source has no events | Schedule params as high-water mark, paging | [Order status](../salesforce-ebs/README.md#flow-2--ebs--salesforce-order-and-shipment-status) |
| **Atom-feed polling** | Fusion apps events | HCM adapter feeds, ordering, future-dated parking | [HCM](../hcm/README.md) |
| **File-based, chunked** | Partner files, large volumes | File Server, stage file (read in segments), PGP | [Catalog sync](catalog-sync/README.md) |
| **On-prem via Agent** | EBS / databases behind firewall | Connectivity Agent, DB adapter | All EBS flows |
| **Global fault handler + error hospital** | Always | Scope handlers, shared logging integration | [Framework](../docs/error-handling-framework.md) |
| **Lookups for config** | Env-specific values, code maps | Lookups, `lookupValue()` | All flows |
| **Business identifiers** | Always | Tracking fields (primary = business key) | All flows |

## Conventions

| Item | Convention | Example |
|---|---|---|
| Integration code | `<SRC>_<OBJECT>_TO_<TGT>` | `SF_OPP_TO_QUOTE` |
| Version | `01.00.0000`, bump minor for mapping changes | `01.02.0000` |
| Connection | `<SYSTEM>_<PROTOCOL>_<AUTH>` | `EBS_DB_AGENT`, `SF_REST_OAUTH` |
| Lookup | `<DOMAIN>_<FROM>_TO_<TO>` | `SF_ACCOUNT_TO_EBS_CUSTOMER` |
| Primary tracking field | Business key | `opportunityId`, `fileName`, `personNumber` |

## Checklist before promoting an integration

- [ ] Tracking fields set to business identifiers
- [ ] Every scope has a fault handler that logs to the error hospital
- [ ] No hard-coded endpoints, org IDs, or credentials
- [ ] Payload contract published in `schemas/`
- [ ] Tested with an invalid payload, a duplicate, and a production-sized file
- [ ] Monitoring alert configured
