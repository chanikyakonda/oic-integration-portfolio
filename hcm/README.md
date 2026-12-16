# Oracle Fusion HCM Integrations — Worker Lifecycle

Covers **new hire**, **assignment change**, and **termination** events flowing out of Fusion HCM to downstream systems (identity, payroll, badge access), plus **bulk inbound loads** with HCM Data Loader (HDL).

## Outbound: event-driven via Atom feeds

```mermaid
sequenceDiagram
    autonumber
    participant SCH as OIC schedule (every 10 min)
    participant ATOM as HCM Atom feeds
    participant REST as HCM REST (workers)
    participant DS as Downstream (IdM / payroll)
    SCH->>ATOM: GET newhire, empassignment, termination (updated-min = last run)
    ATOM-->>SCH: Entries (PersonId, EffectiveDate, ContextId)
    loop each entry, ordered by event time
        SCH->>REST: GET /workers?q=PersonId=... (expand assignments)
        REST-->>SCH: Full worker snapshot
        SCH->>DS: Upsert worker / change / deactivate
    end
    SCH->>SCH: Store high-water mark
```

### Sequencing rules
1. **Process in event order per person.** A hire and an assignment change in the same poll must apply hire first.
2. **Future-dated events wait.** Entries with `EffectiveDate` after today are parked and replayed on that date.
3. **Atom is a trigger, REST is the truth.** The feed says *something changed*; the REST snapshot says *what it is now*. This avoids stale data when several changes happen in one window.
4. **Terminations win.** If a termination and an assignment change for the same person arrive together, the termination is applied last and the assignment change is skipped downstream.

## Inbound: HDL bulk loads

- OIC builds `Worker.dat` from a source file, zips it, uploads via the HCM adapter, then submits *Import and Load Data*.
- OIC polls the load status and pulls the error report for failed lines into the central error table.
- `SourceSystemOwner` + `SourceSystemId` keys make reloads idempotent (`MERGE`).

## Samples

| File | Purpose |
|---|---|
| [samples/new-hire-payload.json](samples/new-hire-payload.json) | Canonical worker message sent downstream |
| [samples/atom-newhire-entry.xml](samples/atom-newhire-entry.xml) | Example Atom feed entry |
| [samples/Worker.dat](samples/Worker.dat) | HDL file for a new hire |
| [../schemas/new-hire.schema.json](../schemas/new-hire.schema.json) | Contract for the downstream message |

## Technologies
HCM REST APIs · Atom feeds · HCM Data Loader · BI Publisher extracts · OIC HCM adapter
