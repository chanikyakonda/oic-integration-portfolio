# Oracle Fusion ERP — Supplier Site Import with Data Readiness

Loading supplier sites into Fusion is easy to start and painful to finish: half the rows fail in the import job
with errors the business can't read. This flow moves those failures **in front of** the upload: every row is
validated and resolved against what already exists in Fusion, and only ready rows are loaded.

> All suppliers, sites, IDs and addresses are mock data.

## Flow

```mermaid
flowchart LR
    SRC["Source system<br/>or business template"] --> R{"Readiness check"}
    BIP["BI Publisher extract<br/>existing suppliers + sites"] --> R
    R -- blocked --> REP["Readiness report<br/>row · key · plain-English reason"]
    R -- ready --> FBDI["FBDI-style import file<br/>CREATE / UPDATE + site ID"]
    FBDI --> UCM["Upload to UCM"]
    UCM --> ESS["ESS: load interface<br/>→ import supplier sites"]
    ESS --> CHK["Import error report<br/>reconciled to readiness report"]
```

## Design points

- **Resolve IDs before loading, not after.** Each site is matched on supplier number + procurement BU + site code
  (case-insensitive). No match → `CREATE`; exactly one → `UPDATE` with its `VENDOR_SITE_ID`; more than one → blocked
  as **ambiguous**, because guessing the wrong site ID silently overwrites a live site.
- **Dependencies are explicit.** A site whose supplier header doesn't exist yet is blocked with "load the supplier
  first", instead of failing deep inside an ESS job.
- **Business-readable errors.** Every blocked row lists its key and reasons in plain English, so procurement can fix
  the data without reading interface table logs.
- **A readiness percentage.** The report gives rows, ready, blocked, creates and updates. Cutover rehearsals track
  this number to 100% before go-live.
- **Country-aware validation.** US addresses require state and a 5- or 9-digit ZIP; other countries keep their own
  formats. Every site must be a pay site, a purchasing site, or both.

## Artifacts

| Artifact | File |
|---|---|
| New sites to load (incl. 4 deliberately bad rows) | [samples/new-supplier-sites.csv](samples/new-supplier-sites.csv) |
| Existing suppliers extract | [samples/existing-suppliers.csv](samples/existing-suppliers.csv) |
| Existing sites extract (incl. a duplicate-key case) | [samples/existing-supplier-sites.csv](samples/existing-supplier-sites.csv) |
| Readiness, resolution and import-file logic (tested) | [../tools/supplier_readiness.py](../tools/supplier_readiness.py) |

```bash
python tools/supplier_readiness.py fusion-supplier-import/samples
```

Sample result: 7 rows → 3 ready (2 CREATE, 1 UPDATE), 4 blocked (unknown supplier, bad ZIP, ambiguous site,
neither pay nor purchasing).

The import file uses a subset of the supplier-site interface columns to show the pattern; a real load uses the
full FBDI template for the target release.
