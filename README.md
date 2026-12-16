<div align="center">

# Enterprise Integration Portfolio — OIC · EDI · ERP · Python

**Designed, documented and tested like production: contract-first integrations across Oracle EBS, Fusion, NetSuite, Salesforce, EDI trading partners and retail POS.**

[![CI](https://github.com/chanikyakonda/oic-integration-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/chanikyakonda/oic-integration-portfolio/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/tests-123%20passing-2EA44F)
![License](https://img.shields.io/badge/license-MIT-blue)
<br/>
![OIC](https://img.shields.io/badge/Oracle%20Integration%20Cloud-Gen2%20%7C%20Gen3-F80000)
![EBS](https://img.shields.io/badge/Oracle%20EBS-R12-F80000)
![Fusion HCM](https://img.shields.io/badge/Fusion-HCM-F80000)
![Salesforce](https://img.shields.io/badge/Salesforce-Sales%20Cloud%20%7C%20SFCC-00A1E0)
![PL/SQL](https://img.shields.io/badge/PL%2FSQL-staging%20%26%20APIs-336791)
![NetSuite](https://img.shields.io/badge/NetSuite-REST-1A4C8B)
![EDI](https://img.shields.io/badge/EDI-X12-555555)
![Python](https://img.shields.io/badge/Python-3.11-3776AB)
![Claude Code](https://img.shields.io/badge/Claude%20Code-AI--assisted-D97757)

[Architecture](#architecture) · [Flagship flow](#flagship) · [Error handling](#errors) · [All flows](#flows) · [More projects](#more) · [Run it](#run) · [About me](#about)

</div>

---

## 📊 At a glance

| 10 | 4 | 17 | 123 | 2 | 0 |
|:---:|:---:|:---:|:---:|:---:|:---:|
| **integration flows and projects** | **JSON Schemas** enforced in CI | **sample files**, incl. failure cases | **automated tests** | **architecture decision records** | **secrets or client data** — scanned on every push |

Every flow ships the way it would on a real project:

| Artifact | What it shows |
|---|---|
| 🔀 Sequence diagram | Who calls whom, sync vs async, where state lives |
| 🗺️ Field-level mapping spec | Source → target, transforms, defaults, validation rules |
| 📜 JSON Schemas | Contract-first design, enforced in CI |
| 📦 Sample payloads | Happy path **and** failure responses |
| 🗄️ PL/SQL | Staging tables, API wrappers, error log and reprocess framework |
| 🐍 Python reference implementation | The mapping and validation logic, unit-tested |
| 🧭 ADRs | *Why* the design is the way it is |

> ⚠️ All examples use mock data and simplified flows. No client or employer code, data, or endpoints are included.

---

## ⏱️ Reviewing this for a role? Start here (5 minutes)

| If you care about… | Open this | What you'll see |
|---|---|---|
| **Solution design** | [salesforce-ebs/README.md](salesforce-ebs/README.md) | Sequence diagrams, sync vs async trade-offs, idempotency keys |
| **Architectural judgement** | [docs/adr/](docs/adr) | Each decision recorded with its context, choice and consequences |
| **Production readiness** | [docs/error-handling-framework.md](docs/error-handling-framework.md) + [plsql/packages/](plsql/packages) | Fault taxonomy, retry with backoff, error hospital, reprocessing |
| **Data mapping rigor** | [salesforce-ebs/mappings/opportunity-to-quote.csv](salesforce-ebs/mappings/opportunity-to-quote.csv) | Field-level spec: transforms, defaults, validation rules |
| **Code quality** | [tools/](tools) + [tests/](tests) | Python reference code, pytest suite, lint and schema checks gated in CI |
| **Legacy modernization** | [docs/soa-to-oic-migration.md](docs/soa-to-oic-migration.md) | Assess → map patterns → build → cut over, with lessons learned |
| **Breadth beyond OIC** | [More projects](#more) | EDI X12, retail POS middleware, legacy → NetSuite, Fusion supplier loads, AI-assisted engineering |

**What this demonstrates:** I design integrations end to end — contract, mapping, orchestration, database layer, error handling, testing and CI — and I document *why*, not just *what*.

---

<a id="architecture"></a>

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph SaaS["Cloud apps"]
        SF["Salesforce<br/>Sales Cloud"]
        SFCC["Salesforce<br/>Commerce Cloud"]
        HCM["Oracle<br/>Fusion HCM"]
    end

    subgraph OIC["Oracle Integration Cloud"]
        RT["Real-time REST<br/>orchestrations"]
        SCH["Scheduled<br/>orchestrations"]
        FILE["File-based<br/>integrations"]
        FAULT["Global fault handler<br/>+ error hospital"]
        LKP["Lookups /<br/>cross-references"]
    end

    subgraph OnPrem["On-premise (via OIC Agent)"]
        EBS["Oracle EBS R12<br/>staging tables + PL/SQL APIs"]
    end

    PARTNER["Partners<br/>SFTP / OCI File Server"]

    SF -- "Opportunity (REST, OAuth2)" --> RT
    SFCC -- "Orders (REST)" --> RT
    RT -- "DB adapter via Agent" --> EBS
    EBS -- "Order / shipment status" --> SCH
    SCH -- "Composite REST" --> SF
    HCM -- "Atom feeds" --> SCH
    SCH -- "HDL zip" --> HCM
    PARTNER -- "Catalog CSV" --> FILE
    FILE --> EBS
    RT -.-> FAULT
    SCH -.-> FAULT
    FILE -.-> FAULT
    RT --- LKP
```

Full write-up: [docs/architecture.md](docs/architecture.md)

---

<a id="flagship"></a>

## ⭐ Flagship flow: Salesforce Opportunity → EBS Quote

A sales rep clicks *Create Quote* in Salesforce; an Oracle ASO quote is created in EBS and the quote number lands back on the Opportunity — without the rep ever opening EBS.

```mermaid
sequenceDiagram
    autonumber
    participant SF as Salesforce
    participant OIC as OIC (SF_OPP_TO_QUOTE)
    participant STG as EBS XX_INT_QUOTE_STG
    participant PKG as XX_INT_QUOTE_PKG
    participant ASO as ASO_QUOTE_PUB

    SF->>OIC: POST /quotes (opportunity JSON, OAuth2)
    OIC->>OIC: Validate against JSON Schema
    alt contract invalid
        OIC-->>SF: 400 + field errors
    end
    OIC->>STG: Insert row (dedup on opportunityId + version)
    OIC-->>SF: 202 Accepted {correlationId}
    OIC->>PKG: PROCESS(stg_id) via Agent
    PKG->>PKG: Resolve customer, items, price list (lookups)
    PKG->>ASO: Create_Quote(header, lines)
    ASO-->>PKG: quote_number / FND messages
    PKG->>STG: status = CREATED | FAILED
    OIC->>SF: PATCH Opportunity (Quote_Number__c, Quote_Status__c)
```

**Why it's built this way**
- **Stage, then apply** — OIC never calls EBS public APIs directly; it lands data in a staging table and a PL/SQL wrapper applies it ([ADR-0001](docs/adr/0001-stage-then-apply.md)).
- **Async acknowledgement** — Salesforce gets a `202` with a correlation ID right away instead of waiting on ASO ([ADR-0002](docs/adr/0002-async-acknowledgement.md)).
- **Idempotent** — `opportunityId + version` is de-duplicated before any EBS API is called, so retries can't create duplicate quotes.
- **No silent overrides** — line totals are recomputed and compared with Salesforce; a mismatch is a business fault, not a quiet fix.

Full detail, mapping spec and payloads: [salesforce-ebs/README.md](salesforce-ebs/README.md)

---

<a id="errors"></a>

## 🚑 Error handling that ops can run

Most integration failures are boring. The goal is to make them **visible, classified, and fixable without a developer**.

```mermaid
flowchart TD
    A[Integration step fails] --> B{Scope fault handler}
    B --> C[Classify fault]
    C -->|Transient| D{Retries left?}
    D -->|Yes| E[Wait 2^n s] --> A
    D -->|No| F[Log to XX_INT_ERRORS]
    C -->|Business / Contract| F
    C -->|System| G[Alert on-call + pause schedule] --> F
    F --> H[Notify owner with business key]
    H --> I[Ops fixes data]
    I --> J[Reprocess: set status = RETRY]
    J --> K[Scheduled reprocessor picks up row] --> A
```

| Fault class | Example | Handling |
|---|---|---|
| **Transient** | HTTP 429/503, agent timeout, DB lock | Exponential backoff (2s, 4s, 8s), then error hospital |
| **Business** | Unknown item, inactive customer | No retry — readable message to the data owner, reprocess after fix |
| **Contract** | Schema violation | No retry — `400` with field-level errors to the sender |
| **System** | Expired certificate, bad credentials | Page on-call, pause the schedule |

Implemented in [PL/SQL](plsql/packages/xx_int_error_pkg.pkb) and [Python](tools/retry.py) (unit-tested). Full framework: [docs/error-handling-framework.md](docs/error-handling-framework.md)

---

<a id="flows"></a>

## 🔁 Featured flows

| # | Flow | Pattern | Systems | Deep dive |
|---|---|---|---|---|
| 1 | Opportunity → Quote | Real-time REST, async acknowledgement | Salesforce → OIC → EBS (ASO) | [salesforce-ebs/](salesforce-ebs/README.md) |
| 2 | Order and shipment status | Scheduled delta sync, Composite API | EBS → OIC → Salesforce | [salesforce-ebs/](salesforce-ebs/README.md#flow-2--ebs--salesforce-order-and-shipment-status) |
| 3 | SFCC order import | Real-time REST into staging | SFCC → OIC → EBS OM | [salesforce-ebs/](salesforce-ebs/README.md#flow-3--sfcc--ebs-order-import) |
| 4 | Worker lifecycle (hire, assignment change, termination) | Atom feed polling, HDL bulk load | Fusion HCM ↔ OIC ↔ downstream | [hcm/](hcm/README.md) |
| 5 | Partner catalog and inventory sync | File-based, chunked, validated | SFTP → OIC → EBS | [oic/catalog-sync/](oic/catalog-sync/README.md) |

---

## 🛠️ Engineering practices

- **Contract-first:** every payload has a JSON Schema in [`schemas/`](schemas), and CI fails if a sample drifts from its contract.
- **Idempotency:** each inbound message carries a business key and is de-duplicated in staging before any EBS API is called.
- **Error hospital:** one global fault handler, a central error table, retry with backoff for transient faults, one-click reprocessing for business faults.
- **Observability:** OIC tracking fields carry business identifiers (quote number, person number, file name), so support searches by what the business knows.
- **Security:** OAuth2 client credentials, certificate-based SFTP, no credentials in code, OIC Agent for on-premise access with no inbound firewall holes.
- **Migration discipline:** a repeatable SOA Suite → OIC playbook — [docs/soa-to-oic-migration.md](docs/soa-to-oic-migration.md).

### Quality gate on every push

```mermaid
flowchart LR
    P[git push] --> C[Confidentiality scan<br/>tokens · keys · IPs · emails] --> L[ruff lint] --> S[Samples validated<br/>against JSON Schemas] --> U[Unit tests<br/>mapping · retry · catalog] --> R[Smoke-run tools<br/>on sample files] --> G((✅ green))
```

---

<a id="more"></a>

## 🧩 More projects

Same standard as the flows above — diagram, spec, mock samples, tested code — in other technologies.

| Project | What it shows | Tech | Tests |
|---|---|---|:---:|
| [**EDI X12 → ERP order-to-cash**](edi-x12-erp/README.md) | Parses interchanges using delimiters from ISA, validates ISA/GS/ST control numbers and counts, maps 850 → sales order, builds the 997 acknowledgement | X12 850 · 855 · 856 · 810 · 997, AS2/VAN | 11 |
| [**Retail POS sales → ERP (Python middleware)**](pos-sales-erp/README.md) | Audits every transaction (items + tax = tenders), holds out-of-balance ones, posts one balanced GL journal per store-day; dev/test/prod configs; scheduler wrapper with exit codes | Python, Linux, cron / enterprise scheduler | 11 |
| [**Legacy midrange → NetSuite order sync**](legacy-netsuite/README.md) | Layout-driven fixed-width parsing, CYYMMDD dates, implied decimals, SHA-256 delta detection, idempotent upserts by externalId for sales and transfer orders | IBM i-style extracts, Oracle SQL, NetSuite REST | 15 |
| [**Fusion ERP supplier-site import with data readiness**](fusion-supplier-import/README.md) | Resolves CREATE vs UPDATE and site IDs before upload, blocks ambiguous matches, plain-English readiness report, FBDI-style import file | Fusion ERP, BI Publisher, FBDI, UCM, ESS | 11 |
| [**AI-assisted engineering with Claude Code**](ai-dev-workflow/README.md) | Least-privilege subagents, hooks, human approval gates, and a confidentiality scanner that runs in CI | Claude Code, Python, GitHub Actions | 17 |

---

<a id="run"></a>

## 🚀 Run it in 60 seconds

```bash
git clone https://github.com/chanikyakonda/oic-integration-portfolio.git && cd oic-integration-portfolio
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                                    # 123 tests
python tools/transform_opportunity.py salesforce-ebs/samples/opportunity-to-quote-request.json
python tools/validate_catalog.py oic/catalog-sync/samples/catalog-sample.csv
python tools/edi_x12.py edi-x12-erp/samples/850-purchase-order.edi
python tools/confidential_scan.py
```

<details>
<summary><b>📁 Repository structure</b></summary>

```
.
├── docs/
│   ├── architecture.md              # Landscape, connectivity, environments
│   ├── error-handling-framework.md  # Fault taxonomy, retry, error hospital, reprocess
│   ├── soa-to-oic-migration.md      # Assess → build → cutover playbook
│   └── adr/                         # Architecture Decision Records
├── salesforce-ebs/
│   ├── README.md                    # Flows 1–3, sequence diagrams
│   ├── mappings/                    # Field-level mapping specs (CSV)
│   └── samples/                     # Request / response / error payloads
├── hcm/
│   ├── README.md                    # Worker lifecycle, Atom feeds, HDL
│   └── samples/                     # REST payload, HDL Worker.dat, Atom entry
├── oic/
│   ├── README.md                    # OIC pattern catalog
│   └── catalog-sync/                # File-based partner integration
├── edi-x12-erp/                     # X12 850 → sales order, 997 ack, mapping spec
├── pos-sales-erp/                   # POS audit + GL journal middleware, env configs, scheduler wrapper
├── legacy-netsuite/                 # Fixed-width layout, landing/prep SQL, delta + NetSuite upserts
├── fusion-supplier-import/          # Supplier-site readiness, ID resolution, FBDI-style file
├── ai-dev-workflow/                 # Claude Code CLAUDE.md, subagents, settings + hooks
├── plsql/
│   ├── ddl/                         # Staging and error tables
│   └── packages/                    # Error framework + ASO quote wrapper
├── schemas/                         # JSON Schemas (enforced in CI)
├── tools/                           # Python reference implementations
├── tests/                           # pytest suite
└── .github/workflows/ci.yml         # Confidentiality scan + lint + schema validation + tests + smoke runs
```

</details>

---

## 🧰 Technologies

| Area | Stack |
|---|---|
| **Integration** | Oracle Integration Cloud Gen2/Gen3, OIC Agent, OCI File Server, SFTP, REST, SOAP/WSDL, JSON, XML, XSLT |
| **Oracle apps** | EBS R12 (ASO, OM, INV, PL/SQL APIs, concurrent programs), Fusion HCM (REST, Atom feeds, HDL, BI Publisher) |
| **Oracle Fusion ERP** | Supplier and site loads, FBDI, UCM, ESS jobs, BI Publisher extracts |
| **NetSuite** | REST record API, sales and transfer orders, externalId upserts |
| **EDI / B2B** | ANSI X12 850, 855, 856, 810, 997; AS2, VAN, SFTP |
| **Salesforce** | Sales Cloud (REST, Composite API, Platform Events), Commerce Cloud (OCAPI / SCAPI) |
| **Legacy & retail** | IBM i-style fixed-width extracts, POS sales audit, GL journal posting |
| **Security** | OAuth2, mutual TLS, PGP, certificate management |
| **Engineering** | Python, pytest, ruff, JSON Schema, Oracle SQL, Bash, GitHub Actions, Git, Claude Code |

---

<a id="about"></a>

## 👋 About me

**Chanikya Konda** — Senior Technology Architect, enterprise integration.

I build and run the integrations that connect ERP, HCM, retail and CRM platforms, from design through production support:

- **Oracle Integration Cloud** — REST, scheduled and file-based orchestrations, OIC Agent, fault handling
- **Oracle EBS, Fusion and Oracle Retail** — PL/SQL APIs, staging-table patterns, data readiness and reconciliation
- **EDI-to-ERP** — partner files and B2B transactions mapped into ERP order and supplier flows
- **Python middleware** — integration frameworks deployed and scheduled across multiple Linux environments
- **AI-assisted engineering** — Claude Code as my day-to-day development environment for design, code, tests and docs

📫 **[Connect on LinkedIn](https://www.linkedin.com/in/chanikyakonda/)** — happy to walk through any flow in this repo.

---

<div align="center"><sub>Licensed under the <a href="LICENSE">MIT License</a> · ⭐ Star the repo if it was useful</sub></div>
