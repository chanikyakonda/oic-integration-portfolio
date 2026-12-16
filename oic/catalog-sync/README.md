# Partner Catalog and Inventory Sync (file-based)

Partners drop a CSV of items, prices, and stock on SFTP. OIC validates it, loads it in chunks, and updates EBS through staging.

```mermaid
flowchart LR
    A[Partner SFTP] -->|poll every 30 min| B[OIC: list + download]
    B --> C{PGP decrypt<br/>+ header check}
    C -->|bad header| R[Move to /rejected<br/>+ email partner]
    C --> D[Stage file: read in segments of 500]
    D --> E[Row validation]
    E -->|valid rows| F[Insert XX_INT_CATALOG_STG]
    E -->|invalid rows| G[Error file back to partner]
    F --> H[Call XX_INT_CATALOG_PKG.APPLY]
    H --> I[Move source to /archive]
```

## Validation rules

Implemented and unit-tested in [`tools/validate_catalog.py`](../../tools/validate_catalog.py):

| Field | Rule |
|---|---|
| Header | Exactly `ITEM_NUMBER,DESCRIPTION,PRICE,INVENTORY_QTY` |
| `ITEM_NUMBER` | Required, pattern `AAA-9999`, unique within file |
| `DESCRIPTION` | Required, ≤ 240 chars (EBS item description limit) |
| `PRICE` | Decimal ≥ 0 |
| `INVENTORY_QTY` | Integer ≥ 0 |

## Design notes
- **Whole-file vs row-level rejection:** a bad header rejects the file; bad rows are skipped and reported, good rows still load.
- **Idempotent:** a file name already in `/archive` is not reprocessed.
- **Chunking** keeps each OIC instance inside payload limits for very large files.

Sample: [samples/catalog-sample.csv](samples/catalog-sample.csv)
