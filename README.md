# Oracle Integration Cloud (OIC) — Enterprise Integration Portfolio

[![CI](https://github.com/chanikyakonda/oic-integration-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/chanikyakonda/oic-integration-portfolio/actions/workflows/ci.yml)
![OIC](https://img.shields.io/badge/Oracle%20Integration%20Cloud-Gen2%20%7C%20Gen3-F80000)
![EBS](https://img.shields.io/badge/Oracle%20EBS-R12-F80000)
![Fusion HCM](https://img.shields.io/badge/Fusion-HCM-F80000)
![Salesforce](https://img.shields.io/badge/Salesforce-Sales%20Cloud%20%7C%20SFCC-00A1E0)
![PL/SQL](https://img.shields.io/badge/PL%2FSQL-staging%20%26%20APIs-336791)
![Python](https://img.shields.io/badge/Python-3.11-3776AB)

Reference architectures, design decisions, and **working, tested artifacts** for
enterprise integrations between **Oracle Integration Cloud**, **Oracle E-Business Suite R12**,
**Oracle Fusion HCM**, **Salesforce** (Sales Cloud and Commerce Cloud), and partner systems.

Every flow here is delivered the way it would be on a real project, with:

| Artifact | What it shows |
|---|---|
| Sequence diagram | Who calls whom, sync vs async, where state lives |
| Field-level mapping spec | Source → target, transforms, defaults, validation rules |
| JSON Schemas | Contract-first design, enforced in CI |
| Sample payloads | Happy path **and** failure responses |
| PL/SQL | Staging tables, API wrappers, error log and reprocess framework |
| Python reference implementation | The mapping and validation logic, unit-tested |
| ADRs | *Why* the design is the way it is |

> ⚠️ All examples use mock data and simplified flows. No client or employer code, data, or endpoints are included.

---

## ⏱️ Reviewing this for a role? Start here (5 minutes)

| If you care about… | Open this | What you'll see |
|---|---|---|
| **Solution design** | [salesforce-ebs/README.md](salesforce-ebs/README.md) | Sequence diagrams, sync vs async trade-offs, idempotency keys |
| **Architectural judgement** | [docs/adr/](docs/adr) | Each decision recorded with its context, choice and consequences |
| **Production readiness** | [docs/error-handling-framework.md](docs/error-handling-framework.md) + [plsql/packages/](plsql/packages) | Fault taxonomy, retry with backoff, error hospital, reprocessing |
| **Data mapping rigor** | [salesforce-ebs/mappings/opportunity-to-quote.csv](salesforce-ebs/mappings/opportunity-to-quote.csv) | Field-level spec: transforms, defaults, validation rules |
| **Code quality** | [tools/](tools) + [tests/](tests) | Typed Python, pytest suite, lint and schema checks gated in CI |
| **Legacy modernization** | [docs/soa-to-oic-migration.md](docs/soa-to-oic-migration.md) | Assess → map patterns → build → cut over, with lessons learned |

**What this demonstrates:** I design integrations end to end — contract, mapping, orchestration, database layer, error handling, testing and CI — and I document *why*, not just *what*.

---

## Architecture at a glance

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

## Featured flows

| # | Flow | Pattern | Systems | Deep dive |
|---|---|---|---|---|
| 1 | Opportunity → Quote | Real-time REST, async acknowledgement | Salesforce → OIC → EBS (ASO) | [salesforce-ebs/](salesforce-ebs/README.md) |
| 2 | Order and shipment status | Scheduled delta sync, Composite API | EBS → OIC → Salesforce | [salesforce-ebs/](salesforce-ebs/README.md#flow-2--ebs--salesforce-order-and-shipment-status) |
| 3 | SFCC order import | Real-time REST into staging | SFCC → OIC → EBS OM | [salesforce-ebs/](salesforce-ebs/README.md#flow-3--sfcc--ebs-order-import) |
| 4 | Worker lifecycle (hire, assignment change, termination) | Atom feed polling, HDL bulk load | Fusion HCM ↔ OIC ↔ downstream | [hcm/](hcm/README.md) |
| 5 | Partner catalog and inventory sync | File-based, chunked, validated | SFTP → OIC → EBS | [oic/catalog-sync/](oic/catalog-sync/README.md) |

---

## Engineering practices shown here

- **Contract-first:** every payload has a JSON Schema in [`schemas/`](schemas), and CI fails if a sample drifts from its contract.
- **Idempotency:** each inbound message carries a business key (`opportunityId` + `version`) and is de-duplicated in the staging table before any EBS API is called.
- **Error hospital:** one global fault handler, a central error table, retry with exponential backoff for transient faults, and one-click reprocessing for business faults. See [docs/error-handling-framework.md](docs/error-handling-framework.md).
- **Observability:** OIC tracking fields carry business identifiers (quote number, person number, file name), so support can search by what the business knows.
- **Security:** OAuth2 client credentials, certificate-based SFTP, no credentials in code, and the OIC Agent for on-premise access with no inbound firewall holes.
- **Migration discipline:** a repeatable SOA Suite → OIC playbook. See [docs/soa-to-oic-migration.md](docs/soa-to-oic-migration.md).

---

## Repository structure

```
.
├── docs/
│   ├── architecture.md              # Landscape, connectivity, environments
│   ├── error-handling-framework.md  # Fault taxonomy, retry, error hospital, reprocess
│   ├── soa-to-oic-migration.md      # Assessment → rebuild → cutover playbook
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
├── plsql/
│   ├── ddl/                         # Staging and error tables
│   └── packages/                    # Error framework + ASO quote wrapper
├── schemas/                         # JSON Schemas (enforced in CI)
├── tools/                           # Python reference implementations
├── tests/                           # pytest suite
└── .github/workflows/ci.yml         # Lint + schema validation + tests
```

---

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                                    # all tests
python tools/transform_opportunity.py salesforce-ebs/samples/opportunity-to-quote-request.json
python tools/validate_catalog.py oic/catalog-sync/samples/catalog-sample.csv
```

---

## Technologies

**Integration:** Oracle Integration Cloud Gen2/Gen3, OIC Agent, OCI File Server, SFTP, REST, SOAP/WSDL, JSON, XML, XSLT
**Oracle apps:** EBS R12 (ASO, OM, INV, PL/SQL APIs, concurrent programs), Fusion HCM (REST, Atom feeds, HDL, BI Publisher)
**Salesforce:** Sales Cloud (REST, Composite API, Platform Events), Commerce Cloud (OCAPI / SCAPI)
**Security:** OAuth2, mutual TLS, PGP, certificate management
**Tooling:** Python, pytest, GitHub Actions, Git

---

## About me

**Chanikya Konda** — Senior Technology Architect, enterprise integration.

I build and run the integrations that connect ERP, HCM, retail and CRM platforms, from design through production support:

- **Oracle Integration Cloud** — REST, scheduled and file-based orchestrations, OIC Agent, fault handling
- **Oracle Retail / ReSA, EBS R12, Fusion** — PL/SQL APIs, staging-table patterns, data readiness and reconciliation
- **EDI-to-ERP** — partner files and B2B transactions mapped into ERP order and supplier flows
- **Python middleware** — integration frameworks deployed across multiple Linux environments, orchestrated with AppWorx
- **AI-assisted engineering** — Claude Code as my day-to-day development environment for design, code, tests and docs

📫 [LinkedIn](https://www.linkedin.com/in/chanikyakonda/) · happy to walk through any flow in this repo.

Licensed under the [MIT License](LICENSE).
