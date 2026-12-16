# Retail POS Sales → ERP (Python middleware)

Every night each store sends its point-of-sale transactions. The middleware audits them, holds back anything
that doesn't balance for a sales auditor, and posts one balanced journal per store-day to the ERP general ledger.

> All stores, SKUs, GL accounts and endpoints are mock data.

## Flow

```mermaid
flowchart LR
    POS["Store POS<br/>nightly file"] --> IN["Inbound dir<br/>(per environment)"]
    IN --> V{"Validate file<br/>header · types · one store-day"}
    V -- rejected --> ERR["Error dir<br/>+ alert"]
    V --> A{"Audit each transaction<br/>items + tax = tenders?"}
    A -- no --> HOLD["Held for<br/>sales audit"]
    A -- yes --> S["Summarise<br/>net sales · tax · tenders"]
    S --> J["Balanced GL journal<br/>accounts from env config"]
    J --> ERP["ERP journal import"]
    J --> ARC["Archive<br/>file + run output"]
```

## Design points

- **Audit before you post.** A transaction whose tenders don't cover items + tax is held, not posted. The rest of
  the store's day still posts, so one bad register doesn't block the ledger.
- **Refunds and gift cards are first-class.** Negative item lines reverse sales; gift-card redemptions debit the
  gift-card liability account, not cash.
- **Idempotent by design.** The batch ID is a hash of store + business date, so re-running a store-day produces the
  same batch ID and the ERP import rejects the duplicate.
- **One code base, many environments.** Directories, endpoints and GL accounts live in
  [`config/dev.json`](config/dev.json), [`test.json`](config/test.json) and [`prod.json`](config/prod.json).
  A test enforces that every environment defines the same keys, so a promotion can't fail on a missing setting.
- **Scheduler-friendly.** [`deploy/run_pipeline.sh`](deploy/run_pipeline.sh) returns distinct exit codes
  (0 posted, 1 rejected, 3 posted with held transactions), so cron or an enterprise scheduler can branch on them.

## Artifacts

| Artifact | File |
|---|---|
| Sample store-day file (incl. refund, split tender, out-of-balance txn) | [samples/store-sales-0104.csv](samples/store-sales-0104.csv) |
| Environment configs | [config/](config) |
| Scheduler wrapper | [deploy/run_pipeline.sh](deploy/run_pipeline.sh) |
| Audit + journal logic (tested) | [../tools/pos_sales.py](../tools/pos_sales.py) |

```bash
python tools/pos_sales.py pos-sales-erp/samples/store-sales-0104.csv --env dev
```

Sample result: 4 transactions posted, 1 held (`R2-T2002`, tenders 10.00 vs sales 10.81), journal balanced at 75.62.
