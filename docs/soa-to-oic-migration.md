# SOA Suite → OIC Migration Playbook

## 1. Assess

Inventory every composite and score it:

| Factor | Question | Impact |
|---|---|---|
| Adapter usage | DB, File, JMS, AQ, Apps adapter? | DB and File map cleanly via Agent; JMS/AQ needs redesign |
| BPEL complexity | Long-running, human tasks, compensation? | Human tasks → OCI Process Automation; long-running → async pattern |
| Mediator routing | Content-based routing rules? | Becomes switch actions or separate integrations |
| Custom Java / embedded code | Any? | Rewrite as JavaScript library or move logic to PL/SQL |
| Volume | Messages per day, payload size | Large files → File Server + chunked stage file actions |
| Transactions | XA / global transactions? | Redesign as stage-then-apply with compensating actions |

Output: each composite tagged **Lift** (rebuild as-is), **Refactor** (simplify on the way), or **Retire**.

## 2. Map patterns

| SOA construct | OIC equivalent |
|---|---|
| BPEL sync process | App-driven orchestration, synchronous trigger |
| BPEL async + callback | App-driven orchestration, async trigger + callback integration |
| Mediator | Switch action / router integration |
| DVM | Lookup |
| XRef | Lookup + staging table, or custom xref table via DB adapter |
| Fault policies | Scope fault handlers + global fault handler + error hospital |
| File adapter poller | Scheduled integration + File Server / FTP adapter |
| Apps adapter (EBS) | DB adapter via Agent calling `XX_INT` wrapper packages |

## 3. Build

- Rebuild per flow, contract-first: copy WSDL/XSD, convert to JSON Schema where the consumer is REST.
- Parallel-run: SOA and OIC both receive the same message in TEST, outputs diffed automatically.
- Move hard-coded values into lookups during the rebuild, not after.

## 4. Cut over

1. Freeze SOA deployments.
2. Drain in-flight instances (async BPEL) or let them complete.
3. Switch source endpoints / schedules to OIC.
4. Keep SOA composites deployed but retired for a rollback window.
5. Decommission after one full business cycle (month-end close for finance flows).

## 5. Lessons

- Migrating is the cheapest time to fix bad error handling. Don't port it.
- Count your XA transactions early. They drive most redesign effort.
- Test with production-sized files. OIC limits behave differently from SOA heap tuning.
