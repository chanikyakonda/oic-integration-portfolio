# Integration Architecture

## 1. Landscape

| Layer | Components | Responsibility |
|---|---|---|
| Sources / targets | Salesforce Sales Cloud, SFCC, Fusion HCM, partners | Systems of engagement and record |
| Integration | OIC Gen3 (integrations, lookups, connections, File Server) | Orchestration, mapping, routing, security mediation |
| Connectivity | OIC Agent (on-prem), private endpoints | Outbound-only access to EBS; no inbound firewall rules |
| On-prem | EBS R12 database, custom `XX_INT` schema | Staging, validation, calls to public Oracle APIs |
| Operations | OIC monitoring, central error table, alert notifications | Tracking, alerting, reprocessing |

## 2. Design principles

1. **Stage, then apply.** OIC never calls EBS public APIs directly with raw payloads. It inserts into a staging table and calls a wrapper procedure. The database owns validation and transaction control, and failed rows can be reprocessed without replaying the source. (See [ADR-0001](adr/0001-stage-then-apply.md).)
2. **Acknowledge fast, finish async.** Salesforce gets a `202 Accepted` with a correlation ID within a couple of seconds. The quote number is pushed back when EBS finishes. (See [ADR-0002](adr/0002-async-acknowledgement.md).)
3. **Business identifiers everywhere.** Primary tracking field = the key the business uses (quote number, person number, file name).
4. **Configuration in lookups, not code.** Org IDs, price lists, and value maps live in OIC lookups promoted per environment.
5. **One fault path.** Every integration's scope fault handlers rethrow into a shared error-logging integration. Operators look in one place.

## 3. Connectivity and security

```mermaid
flowchart LR
    SF[Salesforce] -- "HTTPS + OAuth2 (JWT bearer)" --> OIC
    OIC -- "Connected App, OAuth2" --> SF
    OIC -- "Agent group (outbound HTTPS poll)" --> AG[OIC Agent on-prem]
    AG -- "JDBC" --> EBS[(EBS DB, XX_INT schema)]
    P[Partner SFTP] -- "SSH keys + PGP" --> OIC
    OIC -- "REST basic/OAuth, HDL" --> HCM[Fusion HCM]
```

- Integration user in EBS has execute rights on `XX_INT` wrapper packages only, not on base tables.
- Secrets live in OIC connections and OCI Vault, never in mappings or lookups.
- PGP decryption happens in OIC before the payload touches the staging layer.

## 4. Environments and promotion

| Environment | Purpose | Promotion artifact |
|---|---|---|
| DEV | Build and unit test | Integration `.iar` + lookup CSVs |
| TEST / SIT | End-to-end with test instances | Package export |
| UAT | Business sign-off | Package export |
| PROD | Live | Package export + connection re-config only |

Environment-specific values (endpoints, org IDs, price list IDs) are the only things that change between environments, and they live in connections and lookups.

## 5. Non-functional targets (design targets, not measured claims)

| Concern | Target |
|---|---|
| Opportunity → quote acknowledgement | < 3 s |
| Status sync latency | ≤ 15 min (scheduled delta) |
| Catalog file | 100k rows processed in chunks of 500 |
| Transient fault recovery | Automatic, 3 retries with exponential backoff |
| Business fault recovery | Fix data, reprocess from error table, no source replay |
