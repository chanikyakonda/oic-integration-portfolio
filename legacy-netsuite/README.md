# Legacy Midrange → NetSuite Order Sync

A legacy order system (IBM i / AS400-style) exports orders as a nightly fixed-width file. The integration lands
the raw file, converts it to NetSuite **sales orders** and **transfer orders**, and sends only what changed.

> All orders, customers, items and warehouses are mock data.

## Flow

```mermaid
flowchart LR
    LEG["Legacy system<br/>fixed-width extract"] --> LND["Landing table<br/>raw records, as received"]
    LND --> P["Parse with layout spec<br/>CYYMMDD dates · implied decimals"]
    P --> G["Group header + detail<br/>into orders"]
    G --> F{"Fingerprint<br/>vs last run"}
    F -- same --> SKIP["Skip"]
    F -- new / changed --> PRP["Prep table<br/>NetSuite-shaped JSON"]
    PRP --> NS["NetSuite REST<br/>PUT …/eid:LEG-SO-…"]
    NS --> PRP
```

## Design points

- **Land first, transform second.** The raw extract is stored line by line before any parsing, so a bad
  transformation can be fixed and replayed without asking the legacy team for the file again.
- **The layout is data, not code.** Field positions, types and implied decimals live in
  [mappings/order-extract-layout.csv](mappings/order-extract-layout.csv). When the extract changes, the spec changes;
  the parser does not.
- **Legacy formats handled properly.** `CYYMMDD` dates (century digit 0 = 19xx, 1 = 20xx) and implied-decimal numeric
  fields are converted explicitly and validated; a short or non-numeric record fails with its line number.
- **Delta, not full reload.** Each order is fingerprinted (SHA-256 of its canonical form). Only new or changed orders
  are sent, which keeps API usage and governance limits low.
- **Idempotent upserts.** Every record is sent with `PUT /record/v1/<type>/eid:<externalId>`. A retry after a
  timeout updates the same record instead of creating a duplicate.
- **Order types mapped deliberately.** `SO` → salesOrder with customer and rates; `TO` → transferOrder between two
  different locations; cancelled orders are closed in NetSuite, and cancelled-before-first-sync orders are never sent.

## Artifacts

| Artifact | File |
|---|---|
| Fixed-width layout spec | [mappings/order-extract-layout.csv](mappings/order-extract-layout.csv) |
| Sample extract (2 open SOs, 1 TO, 1 cancelled SO) | [samples/order-extract.txt](samples/order-extract.txt) |
| Previous-run fingerprints | [samples/last-run-state.json](samples/last-run-state.json) |
| Landing / prep DDL and delta MERGE | [sql/landing_prep.sql](sql/landing_prep.sql) |
| Parser, delta and payload builder (tested) | [../tools/legacy_to_netsuite.py](../tools/legacy_to_netsuite.py) |

```bash
python tools/legacy_to_netsuite.py legacy-netsuite/samples/order-extract.txt legacy-netsuite/samples/last-run-state.json
```

Sample result: `10001` UPDATE (quantity changed), `10002` SKIP (unchanged), `20001` CREATE (new transfer order),
`10003` UPDATE to closed (cancelled).
