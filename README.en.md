<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.png">
  <img src="docs/assets/readme/logo-light.png" alt="Prescripta" width="300">
</picture>

**Clinic management for several professions, with a prescription check that says what it does not know.**

[**Try it in your browser**](https://soturine.github.io/Prescripta/demo/?lang=en-US) | [**Watch the video**](https://soturine.github.io/Prescripta/en/#video) | [Install](#install) | [Documentation](#documentation) | [If you are evaluating this project](#if-you-are-evaluating-this-project)<br>
[Ler em português](README.md) | [Leer en español](README.es.md)

[![CI](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/ci.yml)
[![Security](https://github.com/Soturine/Prescripta/actions/workflows/security.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/security.yml)
[![Container](https://github.com/Soturine/Prescripta/actions/workflows/container.yml/badge.svg)](https://github.com/Soturine/Prescripta/actions/workflows/container.yml)
[![Apache 2.0 license](https://img.shields.io/badge/license-Apache--2.0-143d8d)](LICENSE)

</div>

Prescripta is an open-source educational project for clinics where psychology, physiotherapy, medicine, pharmacy and nursing
care for the same people. It brings together the schedule, visit notes, a patient portal, charges and supplies. When someone
prescribes a medicine, it checks allergy, dose and interaction, shows the rule it used and says when information is missing.

<p align="center">
  <a href="https://soturine.github.io/Prescripta/en/#video"><img src="docs/assets/readme/en-US/video.webp" width="760" alt="Narrated video: a day at the clinic, with a prescription blocked by an allergy"></a>
</p>

<p align="center">
  <a href="https://soturine.github.io/Prescripta/en/#video"><b>Watch the narrated video in English</b></a>
</p>

A day at the clinic, 5 min with captions and chapters. You can also [download the file](https://github.com/Soturine/Prescripta/releases/download/media-2.1.0/prescripta-tour.en-US.mp4) or [read the transcript](docs/assets/video/en-US/transcript.md).

<p align="center">
  <a href="https://soturine.github.io/Prescripta/demo/?lang=en-US"><b>Open the demo</b></a> and sign in as front desk, psychologist, pharmacist, physician or patient, with guided tours to show the way.<br>It is about 20 MB the first time, and what you do is gone when you reload.
</p>

> [!WARNING]
> **Do not use it with patients.** Prescripta is not a medical device, has no clinical or regulatory
> validation and does not issue valid prescriptions. Use fictional data only.

## Who it is made for

| Who | What they find |
| --- | --- |
| Psychology practice | A schedule, the profession's own notes and a restricted note that opens only for its keeper. The medicines module can be switched off. |
| Clinic with several professions | Each profession writes in its own template. Whoever books a visit cannot see the record. |
| Clinical pharmacy | Interventions answered by the prescriber, and a catalog that shows its sources and what is still pending. |
| Front desk and management | Portal requests, charges, payouts, supplies by lot, team, modules and plan limits. |
| Patient | Visits, released documents and requests, on the phone and with a separate account. |
| Research and audit | Studies on synthetic data only, and the history of who did what. |

## In plain words

Imagine someone is allergic to ibuprofen and gets a prescription that uses a brand name. A person reading the
brand may not notice it is the same drug. Prescripta notices, blocks it and shows where the information came
from.

Systems like this tend to fail in two ways. They warn too often and people stop reading: studies measure
[46% to 96% of alerts overridden](docs/benchmark/external-references-2026-12.md#segurança-de-medicamentos). Or
they stay silent when information is missing, and silence looks like approval. Prescripta follows three rules:

- **Missing data shows up as missing data.** An unrecognized name, a missing unit or an unrecorded allergy
  never becomes a favorable result.
- **Every warning has a rule, a source and a version.** The result is stored with the data it used, and the
  report reads that record instead of computing again.
- **Artificial intelligence does not decide.** It can explain a finished result or propose items for review.
  Risk, dose and blocking come from code.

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

### The three screens that tell the story

**1. The letter is read, and a person chooses what to accept.** Each item shows its source sentence and page.

<img src="docs/assets/readme/en-US/document-review.webp" width="676" alt="Items found in a fictional letter; the ibuprofen allergy is ticked, with its source sentence and page">

**2. The accepted allergy blocks the drug,** even when it is prescribed by its brand name.

<img src="docs/assets/readme/en-US/blocked.webp" width="620" alt="Prescription blocked: Ibuvida for Ana Exemplo, critical level, with the list of required actions">

**3. When information is missing, the system says so.** The broken band means there was no conclusion.

<img src="docs/assets/readme/en-US/missing-data.webp" width="620" alt="Not enough data: Metfor for Ana Exemplo, with the list of what to complete">

In half a minute: the letter comes in, a person accepts the allergy, and the prescription by brand name is blocked.

<p align="center">
  <img src="docs/assets/readme/en-US/demo.gif" width="760" alt="A made-up letter is attached, the ibuprofen allergy is accepted and the ibuprofen prescription is blocked">
</p>

### The rest of the clinic

| | |
| :---: | :---: |
| <img src="docs/assets/current/en-US/schedule.webp" width="400" alt="The day's schedule by professional"><br>The day's schedule by professional | <img src="docs/assets/current/en-US/clinical-record.webp" width="400" alt="A signed physiotherapy note"><br>A signed physiotherapy note |
| <img src="docs/assets/current/en-US/portal-phone.webp" width="400" alt="The patient portal on a phone"><br>The patient portal on a phone | <img src="docs/assets/current/en-US/finance-charge.webp" width="400" alt="Charge and payment"><br>Charge and payment |
| <img src="docs/assets/current/en-US/pharmacy.webp" width="400" alt="A pharmacy intervention"><br>A pharmacy intervention | <img src="docs/assets/current/en-US/research-workspace.webp" width="400" alt="A study on synthetic data"><br>A study on synthetic data |

There are 46 screens in each language, with dark theme, tablet and phone: see the [gallery on the website](https://soturine.github.io/Prescripta/en/#screens) or the [files](docs/assets/current/). They all come from the real system, through a [script](docs/assets/README.md). The explanations of the rules are still in Portuguese, and the screens say so.

## If you are evaluating this project

**Technologies:** Python, FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript, Tailwind, Docker and GitHub Actions.

| What to look at | Where it is |
| --- | --- |
| Business rules outside routes and screens | [Orchestrator](backend/app/services/clinical_decision_orchestrator.py) and [architecture decisions](docs/architecture/decisions.md) |
| Concurrency handled in the database | [Real contention between connections](backend/tests/test_cds_idempotency_concurrency_pg.py) and the [double-booking constraint](docs/architecture/decisions.md#adr-014--o-banco-impede-a-dupla-reserva) |
| Security and privacy | [Object-level authorization](backend/app/services/object_authorization.py) and [threat model](docs/security/threat-model.md) |
| Several clinics in one database | [A row policy on every owned table](docs/architecture/decisions.md#adr-029--o-banco-protege-tudo-o-que-tem-dono), [tested table by table](backend/tests/test_row_level_security.py) |
| A patient portal with no shortcut into the record | [Only what someone released appears](docs/architecture/decisions.md#adr-040--só-aparece-o-que-alguém-liberou), with [swapped-access attempts](backend/tests/test_portal_content.py) |
| Money kept as entries nobody can edit | [The clinic ledger only grows](docs/architecture/decisions.md#adr-043--o-livro-da-clínica-só-cresce), with [simultaneous payments on PostgreSQL](backend/tests/test_finance.py) |
| Measured document reading | [Hits and misses by kind of page](docs/validation/document-reading.md), from a clean PDF to a dirty scan |
| Limits on AI | [Patient context never goes to an external AI](docs/architecture/decisions.md#adr-017--contexto-de-paciente-não-sai-para-ia-externa) |
| Measured performance | [Report list: 95% of answers within 33 ms](docs/performance/http-benchmark.md) |
| Tests proven to fail | [Protections broken on purpose](docs/audits/saas-evolution/DOGFOOD.md#controles-negativos) |
| What is not good yet | [Limitations](docs/product/known-limitations.md) and [accepted risks](docs/security/accepted-risks.md) |

There are more than 2,300 backend tests, 391 interface tests and 87 browser journeys, repeated by
[CI](https://github.com/Soturine/Prescripta/actions) on every change. The
[demo](docs/product/browser-demo.md) runs the same API in the browser and is tested in Chromium, Firefox and WebKit.

## What is inside

The interface works in Portuguese, English and Spanish, in light and dark themes, on desktop and mobile. It installs as an
app without keeping patients or schedules on the device. Without a network, an action fails at once instead of going out later
unseen. Ctrl+K opens a screen or a patient from the keyboard.
The real state of each feature, with its limit and the test that covers it, is in the
[capability matrix](docs/product/capability-matrix.md). Guides are in Portuguese.

<details>
<summary>See every screen and what it does</summary>

### Care and safety

| Screen | What it is for |
| --- | --- |
| [Schedule](docs/user-guide/schedule.md) | Book, reschedule, check in, record no-shows, keep a waitlist and book repeating visits. The database prevents two bookings at the same time. |
| [Visit records](docs/user-guide/records.md) | A form for each profession, signed so the text cannot change. A restricted psychology record opens only for its keeper. Ready-made templates come in through [one file](docs/interoperability/extending.md), as drafts. |
| [Patient portal](docs/user-guide/patient-portal.md) | Invite who gets in, release each document and answer requests. Patients have [their own address and account](docs/user-guide/portal-for-patients.md). |
| [Finance](docs/user-guide/finance.md) | Charge a visit, receive in parts, refund and close the month. History is never erased. No money moves through the system. |
| [Patients](docs/user-guide/patients.md) | Profile, timeline and care team. Opens only for people with a care relationship. |
| [Letters and documents](docs/user-guide/clinical-documents.md) | Read a PDF, text or scanned page and accept it item by item, with the source excerpt. |
| Medications | Catalog by active ingredient, brands, dose policies and a curation queue. |
| [Clinical check](docs/user-guide/prescription-check.md) | Dose, allergy, interaction, condition, age and coverage in one result. |
| [Clinical pharmacy](docs/user-guide/pharmacy.md) | Record interventions and review exceptions with a second professional. |
| [Reconciliation](docs/user-guide/medication-reconciliation.md) | Import JSON, CSV or a subset of FHIR R4 and decide each difference. |
| [Connections](docs/interoperability/connecting.md) | Let another system read, send data for review or ask before signing, for a set time and with approval. It can also receive signed notices that something changed, without the data. |
| [Protocols](docs/user-guide/protocols.md) | Educational emergency steps, with a record of each run. |

### Evidence, research and governance

| Screen | What it is for |
| --- | --- |
| [Evidence](docs/user-guide/evidence.md) | Versioned sources with explicit links to the rules. |
| [Research and RWE](docs/user-guide/research/README.md) | Studies on synthetic data: cohort, attrition, quality and comparison. No causal claims. |
| Reports | PDF, JSON and CSV built from the decision record, with a verification code. |
| [Audit](docs/user-guide/audit.md) | Events with filters, role and resource. |
| [Assistive AI](docs/user-guide/ai-assistant.md) | Provider, model and key, set by administrators only. |
| [Organization](docs/user-guide/organization.md) | Invitations, modules and limits of each clinic. People who work at two clinics switch from the menu, and the data never mixes. |
| [Platform](docs/operations/organizations.md) | For whoever runs the installation: create and suspend clinics without seeing patients. |
| [Account security](docs/user-guide/account-security.md) | Second factor, recovery codes and other sessions. |

</details>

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

You need Python 3.12 or newer and Node.js 24 or newer.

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

| Role | E-mail and password | Start with |
| --- | --- | --- |
| Physician | `medico@prescripta.local`<br>`Medico@12345` | Patients and the check |
| Front desk | `recepcao@prescripta.local`<br>`Recepcao@12345` | Schedule |
| Nursing | `enfermagem@prescripta.local`<br>`Enfermagem@12345` | Protocols |
| Pharmacy | `farmacia@prescripta.local`<br>`Farmacia@12345` | Interventions |
| Research | `pesquisa@prescripta.local`<br>`Pesquisa@12345` | Studies |
| Audit | `auditor@prescripta.local`<br>`Auditor@12345` | Events |
| Physiotherapy | `fisioterapia@prescripta.local`<br>`Fisioterapia@12345` | Visit records |
| Administration | `admin@prescripta.local`<br>`Admin@12345` | Access and AI |

The fictional patient signs in at `/portal/demo`, with `ana@portal.local` and `Portal@12345`.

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
- It talks to other systems over FHIR R4 and CDS Hooks, with no conformance certificate and tested only against simulators.
  SMART App Launch works for local testing only, and the OMOP CDM 5.4 adapter is partial.
- The catalog and the rules are Brazilian. Outside Brazil, the check never clears anything as suitable.
- It does not read handwriting. Printed scans are read on the server itself, and each number must be checked.
- It does not move money, issue tax documents or handle insurance. Finance records what was already paid, and the
  subscription to the system itself is simulated or goes through Stripe in test mode.
- SMS and WhatsApp are simulated: no message goes out. Invitations, password resets and portal notices are emailed only when
  the installation has a mail server configured.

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
