# EDI X12 → ERP Order-to-Cash

Inbound purchase orders from trading partners become ERP sales orders; the ERP answers with
acknowledgements, ship notices and invoices.

| Transaction | Direction | Purpose |
|---|---|---|
| **850** Purchase Order | Partner → ERP | Create sales order |
| **997** Functional Acknowledgement | ERP → Partner | "We received it and it is structurally valid" (or rejected) |
| **855** PO Acknowledgement | ERP → Partner | Accepted / changed / rejected lines after business validation |
| **856** Advance Ship Notice | ERP → Partner | Shipment, carton and item detail when goods leave |
| **810** Invoice | ERP → Partner | Bill for what actually shipped |

> All partner IDs, items and addresses are mock data.

## Flow

```mermaid
sequenceDiagram
    autonumber
    participant P as Trading partner
    participant VAN as AS2 / VAN / SFTP
    participant INT as Integration layer
    participant STG as ERP staging
    participant ERP as ERP order management

    P->>VAN: 850 interchange
    VAN->>INT: File arrives (archived as received)
    INT->>INT: Read delimiters from ISA, check ISA/IEA, GS/GE, ST/SE counts and control numbers
    alt envelope invalid
        INT-->>P: TA1 / 997 with AK5*R
    end
    INT->>INT: Map 850 → sales order JSON, validate against schema
    INT-->>P: 997 (AK5*A per accepted set)
    INT->>STG: Insert order (dedup on partner + PO number)
    STG->>ERP: Order import
    ERP-->>INT: Order number, line status
    INT-->>P: 855 PO acknowledgement
    ERP-->>INT: Shipment confirmed
    INT-->>P: 856 ASN
    ERP-->>INT: Invoice created
    INT-->>P: 810 invoice
```

## Design points

- **Delimiters come from the ISA segment.** Element separator is ISA position 4, component separator is ISA16,
  segment terminator is the character after it. Partners differ; hard-coding `*` and `~` breaks on the first one that doesn't use them.
- **Two levels of validation.** Envelope and syntax errors go back in the **997** within minutes. Business errors
  (unknown item, bad price) go back in the **855** after the ERP has looked at the order. Partners need both, at different times.
- **Control numbers are evidence.** Every interchange, group and set control number is stored, so "did you get PO-48213?" is a query, not an investigation.
- **Duplicate protection.** Partner + PO number is the business key; a resent 850 is acknowledged but not re-created.
- **Partner-specific rules live in lookups**, not code: UOM conversions, ship-to codes, price tolerances.

## Artifacts

| Artifact | File |
|---|---|
| Sample 850 interchange | [samples/850-purchase-order.edi](samples/850-purchase-order.edi) |
| Mapped ERP sales order | [samples/850-mapped-sales-order.json](samples/850-mapped-sales-order.json) |
| Field mapping spec | [mappings/850-to-sales-order.csv](mappings/850-to-sales-order.csv) |
| Contract | [../schemas/edi-850-sales-order.schema.json](../schemas/edi-850-sales-order.schema.json) |
| Parser, mapper, 997 builder (tested) | [../tools/edi_x12.py](../tools/edi_x12.py) |

```bash
python tools/edi_x12.py edi-x12-erp/samples/850-purchase-order.edi   # prints the order JSON and the 997
```
