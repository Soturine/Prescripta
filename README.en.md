# Prescripta

[![CI](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml)
[![Security](https://github.com/Soturine/Prescripta/actions/workflows/security.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/security.yml)
[![Container](https://github.com/Soturine/Prescripta/actions/workflows/container.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/container.yml)
[![Apache 2.0 license](https://img.shields.io/badge/license-Apache--2.0-143d8d)](LICENSE)

[Ler em português](README.md) | [See the website](https://soturine.github.io/Prescripta/en/)

**A prescription check that shows the rule, the source and what it does not know.**

Prescripta is an educational project about medication safety. It reads the context of a fictional patient,
applies rules written in code and gives one of four answers: it blocks, asks for review, finds no
impediment within the rules it covers, or says it lacks the data to answer. It always shows why.

![From sign-in to a blocked prescription: a letter is read, an allergy is accepted and the check blocks the drug](docs/assets/current/overview.gif)

> **Do not use it with patients.** Prescripta is not a medical device, has no clinical or regulatory
> validation and does not issue valid prescriptions. Use fictional data only.

## The problem

Prescription alerts tend to fail in two ways. They show up too often and without context, so people start to
ignore them: studies measure [46% to 96% of alerts overridden](docs/benchmark/external-references-2026-12.md#segurança-de-medicamentos).
Or they stay silent when information is missing, and silence looks like approval.

Prescripta explores a different answer to both:

- **Missing data shows up as missing data.** An unrecognized name, a missing unit or an unrecorded allergy
  never becomes a favorable result.
- **Every finding has a rule, a source and a version.** The result is stored with the data it used, and the
  report reads that record instead of computing again.
- **AI does not decide.** It can explain a finished result or propose items for review. Risk, dose and
  blocking come from code.

With the demo catalog the favorable answer never appears: no rule has been validated by a specialist, and the
system treats that as missing coverage.

## One example from start to finish

All names below are made up.

1. The front desk books an appointment for Ana Exemplo. They see the schedule, not the record.
2. The physician starts the visit and gains temporary access to Ana's synthetic record.
3. They attach a PDF letter. The system proposes "allergy: ibuprofen" and shows the sentence and page it came
   from. "Mother with diabetes" is left out, because it is not about the patient.
4. The physician accepts only the allergy. The other items are recorded as rejected.
5. They check Ibuvida, a fictional ibuprofen brand. The prescription is blocked.
6. The result shows the allergy, the rule, the source and what is still unknown about the patient.
7. The audit trail records who did what, without copying names or clinical data into the event.

## What is inside

Each row links to the guide for that screen. Guides are in Portuguese. The real state of each feature, with
its limit and the test that covers it, is in the [capability matrix](docs/product/capability-matrix.md).

### Care and safety

| Screen | What it is for |
| --- | --- |
| [Schedule](docs/user-guide/schedule.md) | Book, reschedule, check in, record no-shows and keep a waitlist. The database prevents two bookings at the same time. |
| [Patients](docs/user-guide/patients.md) | Profile, timeline and care team. Opens only for people with a care relationship. |
| [Letters and documents](docs/user-guide/clinical-documents.md) | Read a PDF or text and accept it item by item, with the source excerpt. |
| Medications | Catalog by active ingredient, brands, dose policies and a curation queue. |
| [Clinical check](docs/user-guide/prescription-check.md) | Dose, allergy, interaction, condition, age and coverage in one result. |
| [Clinical pharmacy](docs/user-guide/pharmacy.md) | Record interventions and review exceptions with a second professional. |
| [Reconciliation](docs/user-guide/medication-reconciliation.md) | Import JSON, CSV or a subset of FHIR R4 and decide each difference. |
| [Protocols](docs/user-guide/protocols.md) | Educational emergency steps, with a record of each run. |

### Evidence, research and governance

| Screen | What it is for |
| --- | --- |
| [Evidence](docs/user-guide/evidence.md) | Versioned sources with explicit links to the rules. |
| [Research and RWE](docs/user-guide/research/README.md) | Studies on synthetic data: cohort, attrition, quality and comparison. No causal claims. |
| Reports | PDF, JSON and CSV built from the decision record, with a verification code. |
| [Audit](docs/user-guide/audit.md) | Events with filters, role and resource. |
| [Assistive AI](docs/user-guide/ai-assistant.md) | Provider, model and key, set by administrators only. |
| [Account security](docs/user-guide/account-security.md) | Second factor, recovery codes and other sessions. |

The interface works in Portuguese and English, in light and dark themes, on desktop and mobile.

## Screens

| Blocked result | Not enough data |
| --- | --- |
| ![Prescription blocked by an allergy, with required actions and critical level](docs/assets/current/clinical-result.png) | ![Result with insufficient data and the list of what to complete](docs/assets/current/clinical-abstention.png) |
| **Reviewing a letter** | **The unit's schedule** |
| ![Items extracted from a fictional letter, each with its source excerpt](docs/assets/current/document-review.png) | ![Day schedule with two professionals and fictional appointments](docs/assets/current/schedule.png) |
| **Overview, in English** | **Research on synthetic data** |
| ![Physician overview in English](docs/assets/current/dashboard-en-US.png) | ![Synthetic study workspace with completed stages](docs/assets/current/research-workspace.png) |

The [26 images](docs/assets/current/), the [captioned video](docs/assets/current/overview.mp4) and the
[hash manifest](docs/assets/current/manifest.json) come from a [single script](docs/assets/README.md) that
drives the real system.

## Install

### With Docker

You need Docker with Compose v2.

```bash
git clone https://github.com/Soturine/Prescripta.git
cd Prescripta
docker compose up --build
```

Open <http://localhost:8080>. The API documentation is at <http://localhost:8000/docs>. To stop, run
`docker compose down`.

### Without Docker

You need Python 3.12 or newer and Node.js 22 or newer.

```powershell
# Windows
.\scripts\prescripta.ps1 setup
.\scripts\prescripta.ps1 start --open
```

```bash
# Linux or macOS
./scripts/prescripta.sh setup
./scripts/prescripta.sh start --open
```

Ports, variables and the other commands are in the [local setup guide](docs/getting-started/local-setup.md).
If something fails, see [troubleshooting](docs/setup/troubleshooting.md).

## Demo accounts

The sign-in screen lists these accounts and fills in the password with one click. They are public and exist
only in the demo database.

| Role | E-mail | Password | Start with |
| --- | --- | --- | --- |
| Physician | `medico@prescripta.local` | `Medico@12345` | Patients and the clinical check |
| Front desk | `recepcao@prescripta.local` | `Recepcao@12345` | Schedule |
| Nursing | `enfermagem@prescripta.local` | `Enfermagem@12345` | Protocols |
| Pharmacy | `farmacia@prescripta.local` | `Farmacia@12345` | Interventions and reconciliation |
| Research | `pesquisa@prescripta.local` | `Pesquisa@12345` | Studies and analysis |
| Audit | `auditor@prescripta.local` | `Auditor@12345` | Events and reports |
| Administration | `admin@prescripta.local` | `Admin@12345` | Access and AI settings |

The menu changes with the role, and the server checks every access. Switch to English in the header, then
follow the [first-run journey](docs/product/first-run-user-journey.md).

## How it works

```mermaid
flowchart LR
    A[Browser<br>React and TypeScript] -->|HttpOnly cookie| B[FastAPI API<br>checks capability and relationship]
    B --> C[Rules in Python<br>dose, allergy, interaction, coverage]
    C --> D[(Decision record<br>data, rules, sources and hash)]
    D --> E[Screen, report and audit]
    D -.->|read only| F[Optional AI<br>explains or proposes]
    F -.->|proposal| G[A person reviews]
    G --> D
```

- **Rules live in one place.** Neither the route nor the screen computes risk. The
  [orchestrator](docs/architecture/decisions.md) is the only decision authority.
- **The record is the source of the report.** Decision, events and input data are stored in one transaction
  and verified by hash.
- **Patient context never goes to an external AI.** The
  [gateway](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa) refuses
  before the network. With no AI configured, everything still works.
- **PostgreSQL is the reference database.** SQLite is for local development only.

Details are in [architecture](docs/architecture/overview.md), the
[threat model](docs/security/threat-model.md) and the
[clinical hazard log](docs/security/clinical-safety-hazard-log.md).

## What it does not do

- It does not serve real people, issue prescriptions or connect to Brazil's RNDS or SNCR, or to hospitals.
- It does not cover every drug: the catalog holds a few dozen substances.
- It is not a FHIR server and does not implement CDS Hooks or SMART App Launch. The OMOP CDM 5.4 adapter is
  partial.
- It does not read scanned documents.
- It does not bill, handle insurance or send real messages.

The full list is in [known limitations](docs/product/known-limitations.md). The regulatory context is in the
[external references](docs/benchmark/external-references-2026-12.md).

## Tests

```powershell
.\scripts\prescripta.ps1 test      # lint, types, tests and coverage
cd frontend
npm run test:e2e                   # real browser
```

CI also runs the whole backend on PostgreSQL, with real contention between connections, plus accessibility
checks with axe, visual comparison, the OpenAPI contract, a backup drill, and scans of dependencies, secrets
and images. A passing test shows that the software does what was specified, not that the specification is fit
to care for anyone. See the [gates](docs/testing/ci-and-release-gates.md).

## Documentation

The [index](docs/README.md) is organized by audience and subject, in Portuguese. To contribute, read
[CONTRIBUTING.md](CONTRIBUTING.md). To report a vulnerability, follow [SECURITY.md](SECURITY.md). Changes per
version are in the [CHANGELOG](CHANGELOG.md), and what comes next is in the [roadmap](docs/ROADMAP.md).

## License

[Apache License 2.0](LICENSE). Fonts and icons keep [their own licenses](docs/assets/credits.md). No SNOMED CT,
LOINC, RxNorm or commercial database content is distributed here.
