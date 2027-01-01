# Changelog

## [Unreleased]

## [2.1.0] - 2027-01-01

[Release note](docs/releases/v2.1.0.md).

### Upgrade notes

- The database has one migration, applied on start by Docker or with `python -m app.cli.database`. Copy the database first.
- A refused import now answers `{"code": ..., "message": ...}` in `detail`, as the other errors do. Before, it was a text.

### Added

- **Real e-mail, when the installation has an SMTP server.** Invitations, forgotten passwords and address confirmation for the
  team, and every notice of the patient portal. Each link works once and expires. Without a server nothing leaves the machine.
- **Sign-in with an external account** (OpenID Connect), linked by the person from their own account page. An equal e-mail
  links nothing.
- **The own schedule as a calendar**, by a private address that Google Calendar, Outlook and others can read. It shows no
  patient, and can be replaced or removed.
- **First steps for a new clinic**, read from what was really done, and a start screen that opens each role on its own work.
- **Subscriptions through Stripe in test mode.** A live key stops the application. Never run with a Stripe account.
- `python -m app.cli.subscriptions` checks every subscription with the provider from time to time.
- `scripts/transfer_from_1_9.py` carries the data of a v1.9.0 PostgreSQL database to an empty v2 one. It only reads the source
  and checks the result before keeping it. [Guide in Portuguese](docs/operations/upgrade-from-1-9.md).
- The browser demo has guided tours for seven roles, appointments for today on any day of the week, and made-up data in
  the language of the visitor. `PRESCRIPTA_DEMO_LOCALE` does the same on an installation.
- A narrated video in Portuguese, English and Spanish, each with its own voice, screens, captions and transcript, and the
  [program that makes them](media/README.md).
- The screenshots in `docs/assets/current/` exist in the three languages, with the same 46 scenes in each.

### Changed

- A new password, changed by the person, recovered by e-mail or given by the operator, closes every other way in: open
  sessions, the linked external account and the calendar address.
- The website was rewritten around a day at a clinic, with what is real, simulated or missing on each topic.

### Fixed

- A family member's illness written under a list of allergies no longer becomes an allergy of the patient.
- The reader of documents knows the base medicines by their English names, and "stopped taking" is past use, not current use.
- Every screen opens at its top with the focus on its title. Coming from a scrolled page, it opened in the middle.
- In English and Spanish, labels that stayed in Portuguese or appeared as a code were translated, and the screens whose text
  exists only in Portuguese say so. The page name is no longer cut in the top bar on phones and tablets.
- A reminder that goes out by e-mail is no longer called simulated.
- The arrow keys move only inside their own group of tabs.
- The class and the route of a medicine are shown by name, in the language of the screen.
- The request log is written again, and never with a patient number or a private address in it.

## [2.0.1] - 2027-01-01

Nothing has to be migrated from 2.0.0. [Release note](https://github.com/Soturine/Prescripta/releases/tag/v2.0.1).

### Security

- Clinical checks no longer lose a proven risk. A combined product keeps all its substances, a dose above the maximum is
  reported even when another data item is missing, and an "as needed" dose is compared with the kidney and liver limits.
  Dorflex, Lisador and Neosaldina were treated as plain dipyrone: check again any prescription of them.
- A past reaction written in a sentence, such as "dystonia with Plasil", is found. What nobody recognises is shown as a gap.
- The adrenaline calculator no longer assumes an adult when the age is missing.
- The audit trail keeps which patient fields changed, and no longer their values.

### Added

- Patients, medications and pharmacy interventions are searched, filtered and paged by the server. Before, only the first 100
  could be found on the screen.
- An imported batch can be linked to its patient, on sending or later. Batches made on the screen could not be accepted.
- `PatientRead.revision` and `expected_revision`, so that an edit never overwrites a change made by someone else.

### Changed

- Review decisions are final: imported items and batches, curation items and protocol versions.
- Approving curated knowledge adds names and classes, and never removes those already known.
- Malformed CSV and JSON imports are refused with the reason and the line, up to 1 MB and 2,000 items.
- People write the reason of a pharmacy or curation decision. The screen used to write it for them.

### Fixed

- Physicians see Pharmacy in the menu, a new clinic opens the schedule on its setup, sign-in returns to the address that was
  asked for, and closing a half-filled patient form asks first.

## [2.0.0] - 2027-01-01

Version 2.0 drops everything kept only for older versions. Tags, releases and the git history still hold it.

### Upgrade notes

- **A database of a 1.x version is not converted.** It is refused and left untouched. Start with an empty one: on a local
  copy, `python scripts/prescripta.py reset-demo`; on Docker, `docker compose down --volumes` deletes the old data first.
- The answer of a prescription check has one decision, in `decision`. The repeated fields `status`, `risk_level`,
  `recommendation` and `human_review_required` at the top are gone, and `decision.legacy_status` is now
  `decision.prescription_status`.
- A dose is sent only as `dose`, with value and unit. `dose_mg` and `frequency_per_day` are refused.
- Removed from the API: `GET /patients/{id}/timeline` (use `care-timeline`) and the cohort format without
  `schema_version`. A data quality run needs its study and cohort run.
- The audit no longer stores a copy of the person's name and e-mail. It shows the current name.

### Added

- The second reviewer of a clinical exception finally has a screen: what waits for them, the reason and the findings, to
  approve or refuse with a note. Before, only the API could answer a request made on the screen.
- Every action, resource and state in the audit has a name in the three languages. A test fails if a new one lacks it.

### Changed

- The database starts from one migration in place of 31.
- Research packages say which version of Prescripta wrote them.
- The home panel, financial reports, patient timeline and portal releases answer much faster with a large history. With 2,000
  checks stored, the panel went from about 1.6 s to 60 ms.

### Removed

- Captures, audits, notes and scripts of earlier versions, about 130 MB. The repository keeps only the current gallery.
- The old dose path, the first AI explainer, unused import adapters, the Asaas notice reader and interface parts nothing
  used.
- The second name of the AI task for cohort drafts. Only `cohort_drafting` stays.
- About sixty documents that repeated or contradicted the current ones.

### Fixed

- Exporting the audit with a date filter failed with an internal error, and the exports ignored some filters of the screen.
- The last day of an audit filter was left out, and days followed UTC instead of the clinic's clock.
- The name of who did something was always empty in the audit.
- SQLite stored a time written with another offset as if it were UTC.
- An unexpected error reached the browser as a network failure. It is now a readable answer with the request number.
- An unknown state in the audit had the same green as a released prescription.
- Starting the demonstration again rewrote the clinical fields of patients that were already there.
- Docker Compose ignored the encryption key and the session length set in `.env`.
- The invitation page opened on the next day for anyone looking after 21:00 in Brazil.
- Two reviewers answering the same exception together both saw success, and the last answer erased the first.
- A long treatment written in hours skipped the prolonged use notice, and a protocol with a limit in days refused it. No limit
  changed.
- A treatment of more than ten years is refused as a typing error. A huge number ended in an internal error.
- Study designs, source types, pharmacy reasons and assistant tools now have a name in the three languages.
- The role of the second reviewer must exist. A misspelled one left the request with nobody able to answer.

## [1.9.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Going back to v1.8.0 ends the notices and drops their queue. Nothing else changes.
- `PRESCRIPTA_WEBHOOK_HOSTS` is new and optional. Empty, no notice leaves the installation.
- If another server or a CDN sits in front of the interface, keep the `Cache-Control` that comes from the image.

### Added

- The interface and the patient portal install as an app, each clinic with its own. Nothing about patients is kept on the
  device, and there is no offline use of records.
- Signed notices to connected systems when a patient changes or an import they sent is reviewed. They carry a reference,
  never the data.
- Packs of record templates: one JSON file, checked field by field, that enters as drafts. No code from others runs here.
- Ctrl+K goes straight to a screen or a patient, among those the menu already offers.
- A panel on the home page with who is left to see today and the drafts to sign.
- The schedule remembers the location and whether you use day, week or list. It never remembers a search or a filter.

### Changed

- English and Spanish load only when chosen, which takes about 57 kB off the first visit.

### Fixed

- An action asked without a connection was kept and sent on its own when the network came back, even from another screen.
  Now it fails at once and waits for you to ask again.
- Losing the network in the middle of an action replaced nine screens with an error and lost what was being typed.
- Losing the network showed "you do not have access" on patient records.
- A screen that failed to load left the page blank. It now says so and offers to try again.
- The keyboard lost its place when a window was closed.
- With SQLite, including the public demo, several screens showed UTC times as if they were local.
- The interface served its files without the security headers of the page, and kept the theme script for a week after an
  upgrade.

## [1.8.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Every existing organization is recorded as Brazilian, and nothing changes for it.
- Going back to v1.7.0 ends every connection, and is refused while there is an organization outside Brazil or in Spanish.
- `PRESCRIPTA_METRICS_TOKEN` and `PRESCRIPTA_SMART_ISSUERS` are new and optional. The API does not start with the second one
  outside a local environment.

### Added

- Spanish in the interface, the site, the README and the essential guides, with its own dates, numbers and plurals.
- A country for each organization, apart from language. It sets which documents are checked and suggests currency and time
  zone. A document is never required.
- Brazilian rules never give a favorable answer in an organization of another country. Blocks and alerts still appear.
- Connections for other systems, asked for by a person, approved by an administrator and ending on a date. They read
  patients and lists in FHIR R4, send data for review and ask before signing over CDS Hooks 2.0.
- A SMART App Launch client for local testing, and two example systems in `scripts`.
- `export --transfer` and `import` move an organization to another installation. `new-password` replaces a lost one.
- `scripts/staging.sh drill` rehearses an installation over HTTPS, with an encrypted copy, a restore and measured times.
- Scripts that copy and restore PostgreSQL with encryption, and refuse a file that was altered.
- `/metrics` for Prometheus behind its own key, with alert rules and tests for them.
- `PRESCRIPTA_RESEARCH=false` builds an image 270 MB smaller, without the statistical comparison.
- Professionals can also run the front desk when an administrator allows it, so one person can run a practice.

### Fixed

- The patient list failed for everyone once a patient stored with both an age and a birth date had a birthday. This
  reached every demonstration installed in 2026, from January 1, 2027. Upgrading is enough to fix it. The API now
  answers with the age of the day when there is a birth date.
- Accepting an imported value now follows the rules of the patient form, and "accept all" leaves refused values for review.
- Pix is offered only to organizations that work in Brazilian reais.
- Metrics could grow without limit when a client invented HTTP methods.

## [1.7.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Administration and reception accounts receive the finance permissions; nursing,
  pharmacy and administration receive the stock ones.
- Organizations whose plan includes finance or stock see the new modules. The operator can turn them off in
  **Platform**.
- `PRESCRIPTA_BILLING_PROVIDER` is new. Leave it empty: the simulator runs only locally, and any other environment has no
  online subscription.

### Added

- Clinic finance: price list by service, charges from the schedule, partial payments, refunds, discounts, patient
  credit, session packages, expenses, payouts to professionals, matching with a bank statement, period closing and a
  file for the accountant. No money moves through the system and no tax document is issued.
- Every amount is a whole number in the smallest unit of the currency, and every fact is an entry that is never edited.
  Corrections are new entries with a reason.
- Subscriptions paid by each organization, with a simulated provider: trial, monthly or yearly, upgrade, downgrade, late
  payment and cancellation. The state always comes from asking the provider, so repeated or late notices do no harm.
  Reading and exporting data is never blocked.
- Supplies stock by lot and expiry date, kept apart from the medication catalog. What expires first leaves first, and
  an expired lot cannot be used.

### Changed

- The tab strip keeps the open tab in view on narrow screens.
- Buttons with a longer spoken name now always contain the visible text, so voice control finds them.

### Fixed

- The API now finishes saving before it answers. Until v1.6.0 the answer left first, so a save the database refused at the
  last moment was reported as done, and an immediate second request could miss what had just been saved.

## [1.6.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Reception and care accounts receive the new portal permissions.
- Reminders now go only to people who turned on a channel in the portal. The box ticked by reception no longer sends
  anything by itself. The channel is still simulated.
- Nothing is sent unless `python -m app.cli.messages` runs or an administrator processes the queue on screen.

### Added

- Patient portal at `/portal/<organization>`, with its own accounts, sessions and address. A staff session does not open
  it, and a patient session opens nothing else.
- Access for legal representatives and people the patient authorizes. Each one has a written basis, chosen parts and an
  end date of at most one year. Ending it takes effect on the next request.
- Patients request visits from the services the clinic offers, and reception approves from a list of waiting requests.
  They can confirm, cancel within the clinic's notice period and save the visit to the phone calendar.
- Professionals release documents, signed records or written guidance one at a time. Fields reserved to a profession and
  additions written later stay out, and the screen says so and names who will read it. Reception can withdraw a release
  without seeing its title. Restricted psychology records cannot be released.
- Patients send a PDF or phone photos. The location and device stored in photos are not sent. Someone opens and files
  each one before it enters the record.
- Requests to correct, copy or delete data, with a responsible person and an answer.
- Versioned notices and permissions, a list of open devices, and a copy of the person's data.
- The browser demo opens the portal in the same tab, so a visitor can ask for a visit as the patient and approve it as
  reception.
- Messages through an outbox: opt-in by channel, quiet hours, neutral text, retries, a list of what did not go out, and
  signed delivery receipts.

### Changed

- `POST /api/clinic/reminders/dispatch` also returns `postponed`, `failed` and `without_contact`.
- `ClinicService` has `portal_bookable`.

## [1.5.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Existing accounts of care professions receive the new record permissions.
- `weight_kg` can be `null` when reading a patient, and the prescription check answers 422 `weight_required` without
  it. Clients must not read the absence as zero.

### Added

- Visit records for each profession. Organizations build their own forms on screen, with conditional questions and
  fields reserved for some professions. A published version never changes, and each record keeps the one it used.
- Signed records are fixed. Additions and corrections stay beside the text with author, date and reason. The signature
  shows later changes; it is not a certificate-based digital signature.
- Restricted psychology records, read only by their keeper. Administrators see how many exist and can hand them to
  another psychologist when the keeper leaves.
- Repeating appointments. Reception sees every date and what blocks it before booking, decides what to skip, and can
  move or cancel one date or all the next ones. Two people booking the same hours never end up with half a series.
- One timeline per patient, with visits, records, documents, clinical events, prescription checks, protocols and booked
  hours. Each item names its source and keeps a single copy of the fact. Readers are told which kinds their role does
  not include.
- Scanned pages can be read on the server, in Portuguese, English and Spanish. Nothing leaves the machine. An item with a
  number, or with a word read in doubt in it or in the denial before it, has to be ticked on its own. An illegible page is reported, never filled in.
- Pages in two columns and tables are read in order.
- Document warnings before the review: another person's name, a statement that contradicts the record, or the same text
  already attached.
- Following a patient between visits. When ending a visit, the professional can keep access to the chart for 30, 90 or
  180 days. The default is still to end it. The period is audited, visible to the administration and can end earlier.
- Drafts of visit records save themselves after a pause and before leaving by a link. If the session ends while there is
  unsaved text, the password is asked over the same page and nothing typed is lost.
- Accounts for physiotherapy, speech therapy, nutrition, dentistry and other health professions.
- Reception can register a patient with name, birth date and contact, without clinical access.

### Deprecated

- `GET /api/patients/{id}/timeline`. Use `/care-timeline`.

### Changed

- Booking over a holiday, time off or block now answers `blocked`. It used to answer `outside_availability`.
- Documents in Spanish are read by the same rules as Portuguese and English.
- Audit actions have a label in both languages. Many appeared as English codes.
- A missing answer says why: not asked, not known or declined. It never becomes "no".
- The catalog check fails when a screen uses a text that does not exist.

### Fixed

- A sentence cut by the width of the page lost its denial: "denies" at the end of a line and "allergy to penicillin" on
  the next one was proposed as an allergy.
- "Does not take warfarin, takes heparin" lost the second medication.
- "Is not allergic to", "denies hypertension, diabetes and allergy to penicillin", an answer of "no" after the question and
  conditions of relatives were proposed as facts about the patient.
- A PDF scanned in strips, or with the image inside a group, was reported as fully read.
- Extra spaces, common in justified text, turned "previous use of carbamazepine" into a medication in use.
- "Adverse reaction: nausea with metformin" also proposed metformin as a medication in use. The text does not say so.
- The patient timeline followed the order of typing. An old exam imported today looked like the latest news.
- On local SQLite, two refused requests at the same time could answer an internal error and lose the audit of the refusal.
- The patient page asked for the history of care even without permission to read it, and showed the refusal as an empty
  history.

## [1.4.0] - 2026-12-31

### Upgrade notes

- Run `python -m app.cli.database`. Each existing institution becomes an active organization on the full plan, named
  after its identifier. Accounts, passwords, second factors, recovery codes and open sessions keep working.
- Only the operating institution (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`) can change the shared medication catalog.
  Before, an administrator of any institution could change maximum doses for everyone.
- `POST /api/users` answers 409 when the e-mail already has an account in another organization. Send an invitation.
- Going back to 1.3.1 works while nobody belongs to two organizations. See `docs/operations/organizations.md`.

### Added

- One installation can serve several clinics. A person signs in once and can belong to more than one organization,
  with separate roles and permissions, and switch between them without a second account.
- Single-use invitations, valid for seven days. People who already have an account confirm their own password and
  second factor. The system does not send e-mail.
- Each organization has modules and limits, checked by the API separately from personal permissions. Lowering a plan
  never deletes or hides records. The plans are examples without prices.
- People can change their own password, which ends their other sessions. A password chosen by whoever created the
  account has to be replaced before it opens a second organization.
- A platform console shows name, plan, state and counts of each organization, never patients or staff.
- Administrators can export everything as a ZIP with checksums and request deletion, which waits 30 days and can be
  undone. The final deletion only runs from the command line.
- `python -m app.cli.organization` creates the first organization of a new installation, exports, deletes, resets a
  lost second factor and invites an administrator when nobody can sign in.

### Security

- On PostgreSQL, every table that belongs to an organization or a person now has a row policy, up from 18 tables. The
  aggregate research view no longer bypasses them.
- An organization can no longer lose its last administrator.
- The restore drill compares every table and every row policy. A copy that lost the policies now fails.

## [1.3.1] - 2026-12-31

### Added

- A public demo runs the interface and the original Python API inside the browser, with no server and no external
  requests after loading. Data is fictional and disappears on reload. See `docs/product/browser-demo.md`.
- The DCB importer reads the spreadsheet as Anvisa publishes it. It undoes CAS numbers that Excel turned into dates
  when the check digit confirms the result, leaves unprovable ones blank and lists them. The operator still downloads
  the official list, which is not part of this repository.

### Changed

- Two schedule browser tests no longer depend on the time of day or on how fast the week loads.
- `recovery-evidence.json` is now plain JSON, without a checksum line before it.
- Dependabot keeps nginx on the stable line. FastAPI, React Query and the form resolvers got compatible updates.

## [1.3.0] - 2026-12-31

### Upgrade notes

- `hypertension` and `diabetes` accept `null`, which means "not reported". The migration turns every stored `false`
  in these two fields into `null`, because `false` was the default nobody had confirmed. Ask again.
- `PatientRead` has a new field, `clinical_states`. Lists of reports and imports return 100 items by default, with the
  total in `X-Total-Count`.
- The Compose migration step now runs `python -m app.cli.database`, which also creates the database user the API
  connects as. Other PostgreSQL installations keep working as before and get a startup warning until they adopt it;
  see `docs/operations/docker.md`.
- Only the operating institution can change the shared AI key and model (`PRESCRIPTA_PLATFORM_INSTITUTION_ID`).

### Clinical safety

- "Not reported", "confirmed absent" and "conflicting" are separate states in rules, reports, AI, documents, imports
  and screens. "No known kidney disease" no longer raises kidney alerts, and an empty answer no longer counts as "no".
- Printed reports list the missing data and what the person denied, use words instead of internal codes, and write
  numbers the Brazilian way. A blocked prescription no longer prints dose and frequency in the patient guidance.
- Imports read what the source states: refuted, ended, on-hold, not-started or "do not give" records do not become current data, and "no known
  allergies" counts only after a person accepts that item. Bulk acceptance skips them.
- Labels from the clinical vocabulary are read as themselves. "Cirrhosis" sent as text in Portuguese used to become
  only "liver function to review", with a lower weight.
- "Nega alergia" and "Não informado" typed in a list are read as an answer and as a gap, not as names of allergies.
- Substances are matched against the official Brazilian list (DCB) once the operator imports it. "Varfarina 5 mg" is
  recognized, and different inorganic salts are no longer confused.

### Security

- An import could point to a patient of another institution, read the current record and write to it. It now requires
  the same institution and the care relationship, as do AI tasks about a patient. This also affected 1.2.1.
- PostgreSQL row-level policies on 18 tables refuse another institution even if a query forgets the filter.
- An authorization matrix with 248 operations and nine profiles is generated from the running API and tested.
- AI answers that are cut, filtered or refused are discarded. Text with a quantity the evidence does not have, or with
  known phrases of clearance or change of treatment, is replaced by the local text. The list of phrases is finite.
- Counselling summaries belong to one source text, provider and model, and a review applies to the summary on screen.

### Fixed

- After a second start, two medications were saved with empty lists as `null` and the whole medication list failed.
  The migration repairs affected databases.
- The three FHIR examples on the import screen were refused by the API, and a valid R4 `AllergyIntolerance` too.
- A failed decision on an imported item now shows a message.
- Provider timeouts and odd replies no longer cause error 500 in protocols, documents and the catalog.
- Reading long documents no longer slows down with the square of the text (20 s to 1.3 s in the test case).
- The website asked for Node.js 22; it now takes the minimum from the project.

### Changed

- One OpenAPI contract in Git, compared with the last released tag. The full file goes with each release.
- `RiskEngine` returns alerts and dose only; the orchestrator is the single source of status and risk.
- Form validation moved to `@hookform/resolvers` 7. The breaking changes affect adapters the project does not use.
- nginx 1.30.9 and PostgreSQL 17.12. Dependabot now watches the base images.

## [1.2.1] - 2026-12-30

No change to clinical rules, the API contract or the database.

### Documentation

- Logo, a 22-second demo and screens readable on phones in both READMEs, with a plain-language section and one
  for people evaluating the project.

### Changed

- Build tools moved to Vite 8, the React plugin 6 and TypeScript 6.0. `esbuild` and its install script are no
  longer part of the project.
- Icons moved to lucide-react 1.x and the server's optional `websockets` package to 17.
- TypeScript 7 waits for `typescript-eslint`, which accepts versions below 6.1 only.
- Test tools moved to Vitest 5 and jsdom 31, SBOM generation to `cyclonedx-bom` 9, and the backend to
  `cryptography` 51, `argon2-cffi-bindings` 26 and FastAPI 0.169. Stored passwords and second-factor secrets
  written by the previous versions still open.
- Node 26 LTS builds the interface in CI and in the image. The minimum for local use is now Node 24; versions
  before 24.15 show an install warning from jsdom, which only the component tests use.
- Translations moved to i18next 27 and react-i18next 18, and the test matchers to jest-dom 8.

## [1.2.0] - 2026-12-30

Details, evidence and what was not tested: `docs/audits/2026-12-integral-evolution/`.

### Security and data integrity

- A document review with nothing selected no longer accepts every extracted item. Only accepted items
  reach the patient context, checks, reports and AI; rejected and pending text stays out.
- Patient context can only go to a local AI provider. The gateway refuses external providers before any
  network call.
- Closed reads across institutions in reports, imports, pharmacy and research objects, and made the login
  lockout atomic.
- Second factor lifecycle: enrollment, one-time recovery codes, replay protection, administrator reset and
  ending other sessions.
- Expired zlib exceptions removed. Base images and dependencies updated: Python, npm and frontend image
  scans report no HIGH or CRITICAL finding. The backend image has one: CVE-2026-146838 in glibc, which has
  no Debian 13 package. The converters that reach it are removed, and the risk is accepted until
  2027-01-31; see `docs/security/accepted-risks.md`.
- Reports and explanations check the stored decision against its hash and refuse a changed record (409).

### Clinical rules

- Allergies, interactions and duplicates match brands, salts, combinations and classes on both sides, and
  unrecognized names are listed as not evaluated.
- Dated allergic reactions stay active allergies, and lists split by blank lines are read in full.

### Added

- Clinic schedule: booking, rescheduling, check-in, no-show, waitlist, blocks, simulated reminders and
  encounters with temporary record access. PostgreSQL exclusion constraints prevent double booking.
- PDF and text letters read by rules, with page and excerpt for each item and item-by-item review.
- Dark theme, account security screen, complete PT-BR and EN-US interface and plain-language copy.
- `/ready` endpoint that requires the database and applied migrations.
- One setup command for Windows, Linux and macOS (`scripts/prescripta.*`).
- Public website in `site/`, English README, 26 screenshots and a captioned video.

### Changed

- Opening a report no longer issues one. Issuing is an explicit POST, with audit.
- The prescription form starts empty instead of suggesting a dose.
- `/api/reports` filters access in SQL: 1,506 to 3 queries and 2,959 to 34 ms (p50) with 500 reports.
- PDF reports keep Portuguese accents.
- Every page fits a 320 px screen (400% zoom) without sideways scrolling.

### Removed

- `scripts/setup-dev.ps1`, `dev.ps1`, `check-install.ps1` and `reset-demo-db.ps1`, replaced by
  `scripts/prescripta.*`.
- Unused counseling providers that bypassed the AI gateway, and other orphan definitions.

## [1.1.0] - 2026-11-08

### Assurance audit 2026-11 (see `docs/audits/2026-11-prescripta-assurance/`)

- authz: patient list scope now uses exact JSON-array membership on SQLite and PostgreSQL; on
  PostgreSQL the previous `LIKE` predicate made `GET /api/patients` fail with 500 for clinicians,
  and on SQLite it matched capability substrings (PRE-06);
- clinical: one monotonic age-risk composition shared by the base engine, orchestrator and
  alternatives; age-only elevation is capped at `alto` pending clinical review (PRE-01);
- CDS: ambiguous presentations fail closed with `409 ambiguous_medication` and candidates;
  observations are explicitly reported as `not_evaluated`; concurrent idempotency conflicts
  replay or return 409 without orphan audit rows (PRE-02/03/04); access docs generated from the
  capability templates and tested (PRE-09);
- OpenAPI: v1.0.0 snapshot frozen as baseline, `openapi-v1.1.0.json` is the new candidate (frozen at release)
  (additive optional field `observations_evaluation`);
- security gates: exact Gitleaks fingerprints for three synthetic idempotency values, PR secret
  scan given the token it now requires, and the CI PostgreSQL job runs the scope-parity test;
- dependencies: Dependabot #67 (backend lock: pip-audit 24 → 0), #65 plus non-breaking
  `npm audit fix` (npm high 6 → 0) and #66 (SHA-verified actions) integrated; majors #37, #39–#42
  deferred or blocked with reasons in the audit triage;
- images: expired CVE-2026-14456 exception removed after moving the distroless runtime to a
  digest with the Debian fix; nginx runtime 1.30.4 → 1.30.6 (34 HIGH/CRITICAL → 0); narrow
  14-day zlib exception; weekly scheduled Container scan; separate Dependabot security groups;
- auth: access tokens carry `jti`; logout revokes the presented cookie/Bearer token server-side
  until its `exp` (new `revoked_access_tokens` table, migration `b11a2c3d4e50`); tokens without
  `jti` are rejected, so existing sessions must log in again after upgrading (PRE-05).
- config: one `is_local_environment` definition; non-local environments reject JWT secrets
  shorter than 32 bytes and the placeholders published in the repository;
- alternatives scan the whole catalog instead of the first 50 entries; audit search treats `%`
  and `_` literally.
- alternatives: screened by the same orchestrator without inheriting the original drug's dose,
  never shown as `liberado`, explicitly `candidate_for_human_review` with dose not evaluated,
  transparent similarity ranking, localized card (ADR 011);
- CDS: observations received but not evaluated now block `evaluated_no_issue` and appear in
  `coverage.not_evaluated`; ADR 010 documents the age-composition policy as pending clinical review.
- dose display: alert texts no longer use scientific notation (`1.2E+3 mg`) and the frontend no
  longer rounds small doses (`0.0005 → 0.001`); a concentration × volume dose declares the missing
  concentration ceiling as not evaluated (scenarios derived from public Anvisa alerts 4612/4614/5063);
- session: no logout of a fresh login by a stale page-load request, login waits for an in-flight
  logout, and logout propagates across tabs without sharing any token.
- alternatives: a placeholder therapeutic class no longer counts as similarity (an analgesic was
  being offered an antibiotic, a local anesthetic and an antidepressant); class matches are labelled
  as such;
- database: index on `patients.institution_id` (migration `c12b3d4e5f60`); release evidence derives
  governed Trivy exceptions from `.trivyignore.yaml` and refuses expired ones;
- tests: the backend suite runs fully on PostgreSQL through an opt-in harness, and CI runs real
  concurrent idempotency requests on PostgreSQL.
- decision blocks pinned by tests found through agent-led mutation (NEW-23, NEW-24): a maximum
  detected only by Dose Intelligence (per procedure, cumulative or daily) blocks the aggregate
  decision; a non-critical finding under full coverage requires review; `ClinicalDecisionEnvelope`
  rejects a favorable decision that carries any finding (fail closed, like its other invariants).
- dead code confirmed by Derivanta Engine and removed (`core/constants.py`, `MASS_TO_MG`,
  `VOLUME_TO_ML`, `require_roles`); weight-based dose bases have a single definition. TOTP
  verification is covered by RFC 6238 vectors; MFA enrollment is documented as missing.
- accessibility by profile: every demo profile walks its own menu under axe in a real browser;
  fixed a nested second `main` on protocols and research, text contrast below 4.5:1 on patients and
  the dashboard, the empty-state heading level, and a patient-list request that answered 403 to
  auditing and safety profiles on the protocols page. ADR 012: the orchestrator is the only decision
  authority; `RiskEngine` status is an internal signal.

## [1.0.0] - 2026-08-24

### Stable demo workstation

- task-first clinical/research shell, compact navigation and complete mobile “More” access;
- semantic design tokens, human-readable workflow states and progressive technical details;
- coherent Research workspace with URL deep links, accessible aggregate charts and tabular fallbacks;
- human-labelled Pharmacy selection and bounded FHIR/import internals behind technical disclosure;
- selected local Health Icons with CC0 provenance, hashes and executable SVG sanitization checks;
- evergreen OpenAPI, qualification and release metadata, plus an exact-SHA release policy;
- stable current screenshots, versioned v1 archive and reproducible asset manifests.

This stable label describes the repository demo baseline only. Prescripta remains synthetic,
educational and unvalidated for clinical, causal, regulatory, FHIR-network or production use.

## [0.10.0] - 2026-08-24

### Interoperability, Operations & Stabilization

- aggregate traversal budgets close numeric fail-open paths across nested payloads;
- Agent Runtime v2 chooses and executes registered tools server-side with object scope,
  server budgets, idempotency, cancellation and mandatory human review;
- governed Evidence acquisition adds provider limits, bounded retry, real process TTL cache,
  concurrency-safe plan versions and review-preserving deduplication;
- bounded FHIR R4 JSON subset preserves coding and lineage, blocks ambiguous payloads and requires
  idempotent, tenant-scoped human reconciliation;
- safe request IDs/logging, bounded metrics, PostgreSQL recovery qualification, benchmark budgets,
  OpenAPI compatibility policy and build-once release provenance;
- CodeQL 4.37.7 adopted after inspection; remaining Dependabot majors/groups deferred to v1 freeze.

This release remains synthetic/demo/educational only. It is not clinically, causally, FHIR,
SMART, regulatory or production validated.

## [0.9.3] - 2026-08-13

### Advanced Research Methods, Agentic Evidence & Security Hardening

- bounded linear numeric parsing and CDP argument isolation close the three known CodeQL findings structurally;
- independent synthetic PSM/IPTW reference fixture, richer overlap/balance diagnostics and deterministic sensitivity grids;
- PostgreSQL-authoritative NL→SQL planner budgets plus database-enforced read-only execution;
- versioned PubMed/Crossref/OpenAlex metadata acquisition with safe XML, bounded retry, rights/provenance and review-preserving dedupe;
- bounded research-agent templates with tool allowlists, budgets, audit, cancellation and mandatory human checkpoints;
- direct-main and version-tag rulesets, evidence-based stale-branch cleanup and inspection-only Dependabot review.

This release remains synthetic/demo/educational only. It makes no clinical, epidemiological,
causal, regulatory or production-readiness claim.

## [0.9.2] - 2026-08-11

### Research Copilot v2 e Comparative RWE

- comparação determinística de coortes sintéticas com Table 1, missingness, SMD, risco,
  diferença de risco, RR, OR, intervalos, pessoa-tempo e incidência;
- PSM e IPTW experimentais com estimand/configuração explícitos, overlap, balance, ESS, pesos
  extremos, abstention e salvaguardas permanentes contra alegações causais;
- Research Copilot v2 proposal-only para protocolo, conceitos, evidência e explicações, com
  grounding, proveniência, revisão humana e evals adversariais;
- Literature workspace com extração por fonte/locator e resistência a prompt injection;
- NL→SQL experimental desativado por padrão, validado por AST, limitado a view agregada e
  escopado por instituição, estudo e snapshot antes de execução humana explícita;
- ponte “Explorar em RWE” cria apenas um draft de pesquisa a partir de achado auditado;
- Research Package v3 preserva lineage comparativo, métodos e evidências sem linhas de paciente.

### Limitações

- somente dados sintéticos/demonstrativos; sem validação epidemiológica, clínica ou regulatória;
- PSM/IPTW não têm validação externa independente e não autorizam conclusão causal;
- query assistant continua default-off e o conteúdo de IA permanece proposta pendente de revisão.

## [0.9.1] - 2026-08-11

### Terminologia e OMOP parcial

- registro institucional de fontes/releases com licença, proveniência, checksum, import seguro e
  idempotente de subsets fornecidos pelo operador, busca limitada e drift;
- mappings versionados, suggestion-only e aprovados somente por revisor humano independente, com
  conceito Standard ativo, domínio compatível e falha fechada em ambiguidade;
- adapter sintético OMOP CDM 5.4 parcial para sete tabelas, preservando valores de origem e conceito
  zero quando não mapeado, com manifest, métricas, hashes e matriz de compatibilidade honesta;
- UI PT-BR/EN-US para registro, licenças, conceitos, fila de mapping, preview/export e histórico.

### Reprodutibilidade e supply chain

- Data Quality passa a ser escopado pelo cohort run/snapshot exato; outcomes revisados são fixados no
  plano e no run, sem interferência de achados ou versões não relacionados;
- Research Package v2 agrega lineage terminológico/OMOP, hashes por arquivo e verificador de
  adulteração, permanecendo aggregate-only e synthetic/demo-only;
- npm 11.18.0 e install scripts pinados por path/versão; workflow de tag produz e atesta SBOMs de
  dependências e imagens, além de checksums.

### Limitações

- DQD não foi executado; Achilles/ATLAS e readiness para rede OHDSI não são suportados.
- Nenhum vocabulário completo/licenciado é distribuído e não há validade clínica, causal,
  regulatória, OMOP completa ou RWE real.

## [0.9.0] - 2026-08-09

### Research & RWE MVP

- Study Workspace em cinco áreas com prontidão em oito etapas, protocolo e outcomes versionados,
  revisão humana independente e detalhes técnicos progressivos;
- Cohort DSL v2 declarativa, compatível com v1, com grupos `all`/`any`, profundidade e custo
  limitados, temporalidade, builder visual acessível, prévia agregada e attrition;
- Data Quality ganha runs persistidos, dimensões, acknowledgement auditado e bloqueio de análise
  apenas para finding crítico aberto;
- Analysis Plan e Research Analysis Run executam somente métodos descritivos allowlisted, com
  Table 1, missingness, prevalência com denominador/janela e hashes estáveis;
- Patient Journey falha fechado fora de fixture sintética e Research Package exporta somente
  arquivos lógicos agregados com manifesto e hashes por arquivo;
- Research Copilot v1 permanece proposal-only, estruturado e revisável; aceitação cria draft nunca
  revisado e não existe tradução de linguagem natural para SQL.

## [0.8.9] - 2026-08-09

### Qualidade e supply chain

- quality ratchets independentes elevam cobertura combinada/branches do backend e statements,
  branches, functions e lines do frontend, com validação incremental documentada;
- cenários adversariais cobrem contratos/fallback do AI Task Router, transições de Research,
  autorização farmacêutica e regras profissionais sem reduzir severidade;
- install scripts npm usam inventário fail-closed por path e versão exatos; Actions permanecem
  fixadas por SHA;
- imagens recebem scan HIGH/CRITICAL e SBOM CycloneDX; manifests de dependência e SBOMs recebem
  attestations de provenance no workflow de tag.

### Containers e operação

- imagens backend/frontend multi-stage usam bases oficiais fixadas por digest, runtime sem root,
  filesystem somente leitura, capabilities removidas e healthchecks;
- Compose inclui PostgreSQL interno, migration one-shot idempotente, dependências por health,
  segmentação de rede e limites de recursos;
- smoke reproduzível valida build, migrations, health, restart e usuários sem repetir pytest,
  Vitest ou Playwright.

### Produto, i18n e documentação

- shell healthtech light-first organiza cuidado, evidência, pesquisa e governança, com drawer e
  barra inferior mobile;
- dashboard, paciente, checagem clínica, farmácia, evidências, Research e auditoria recebem
  hierarquia e componentes de domínio com aprofundamento progressivo;
- PT-BR e EN-US usam catálogos estáticos, detecção segura, override persistido, equivalência de
  status e preservação de códigos, unidades e valores canônicos;
- ajuda contextual, guia por rota, glossário, arquitetura frontend, threat model, hazard log,
  roadmap e screenshots sintéticos foram atualizados.

## [0.8.8] - 2026-08-08

### Workflows e segurança clínica

- faixa usual de dose passa a usar contrato dimensional explícito, limites inclusivos, escopo,
  normalização corporal e precisão `Decimal`;
- transações de aplicação são centralizadas no request unit of work; serviços executam `flush()` e
  rollback inclui domínio e auditoria;
- enfermagem recebe prescrição estritamente vinculada a versão de protocolo institucional aplicável,
  credencial, vigência, vínculo e coassinatura;
- intervenções farmacêuticas ganham lifecycle, optimistic locking, idempotência, eventos,
  reconciliação por item e revisão de formulação sem alteração automática da prescrição.

### Research, RWE e evidências

- estudos, protocolos, concept sets, coortes e outcomes institucionais/versionados com revisão humana
  independente e imutabilidade após revisão;
- cohort DSL declarativa sem SQL livre, com allowlist, budget, execução determinística aggregate-first,
  attrition, snapshots e hashes canônicos;
- timeline sintética, regras iniciais de Data Quality e workspace Research com estados de permissão,
  cohort builder, runs, provenance e Copilot proposal-only;
- `EvidenceSource` e `EvidenceLink` registram fontes e relações rastreáveis sem atribuir validade
  científica automática.

### IA, segurança e dependências

- AI Task Router aplica task/template/schema, classificação, policy de provider, minimização, source
  grounding, fallback e revisão de `AIInteraction`, sem escrita do LLM no domínio;
- React Router 7.18.2 está fora da faixa afetada atualizada de `GHSA-qwww-vcr4-c8h2`; a exceção
  temporária foi encerrada e high/critical volta a falhar sem allowlist;
- backend, frontend e CodeQL receberam updates compatíveis reproduzidos em commits próprios; majors
  Node/Vite/jsdom/Lucide e o `pydantic-core` isolado foram deferidos com blockers documentados;
- `cryptography` 50.0.0 corrige `PYSEC-2026-3552`/`CVE-2026-69247`, detectado pelo `pip-audit` no
  gate final, com Fernet, credenciais e startup revalidados;
- migrations reversíveis, seeds idempotentes, testes backend/frontend/E2E, SBOMs, threat model,
  hazard log, roadmap e documentação da release foram ampliados.

## [0.8.7] - 2026-07-29

### Segurança clínica

- Quantidades dimensionais exatas para massa, volume/concentração, bases corporais, taxa, intervalo,
  duração, PRN e exposição, com arredondamento rastreado e abstention em ambiguidade.
- Relações clínicas explícitas, purpose/capability, care team/episode e break-glass governado; mesmo
  tenant deixa de conceder acesso implícito.
- Perfis profissionais por capacidades, segmento psicológico separado e override com segundo médico
  independente.

### Segurança e dependências

- Transporte externo fixado no IP validado, Host/SNI original, policies por provider, redirects/proxy
  bloqueados e limites de resposta/timeout.
- Backend, React 19.2.8, React Query, Playwright, Tailwind 4 e Actions por SHA atualizados após revisão
  individual; `pydantic-core` incompatível foi deferido corretamente.
- Risco temporário do React Router limitado por gate com expiração em 15/08/2026.

### Frontend, testes e documentação

- Novo design system e shell responsivo por capacidades, dashboards profissionais, workspaces e
  checagem dimensional com cobertura/abstention/auditoria explícitas.
- Coverage Vitest, Playwright real para autorização/dose/override, axe, snapshots visuais,
  mobile/tablet/reduced motion e estados de falha/retry/vazio.
- Capturador multiplataforma substitui a vitrine por assets fictícios v0.8.7 e manifesto SHA-256;
  auditorias, runbooks, threat model, hazard log e notas de release atualizados.

## [0.8.6] - 2026-07-29

### Segurança clínica e integridade

- Decisão canônica com cobertura explícita, abstention e precedência de `CRITICAL`/hard block.
- Dose dimensional sem peso, limite ou sexo imputado silenciosamente.
- Snapshot clínico imutável, JSON canônico versionado e relatórios históricos snapshot-only.
- CDS resolve medicamento, rulesets e fontes no backend e usa idempotência persistente.
- Override separado da decisão, com justificativa, proibição para crítico/hard block e segundo revisor.

### Segurança da aplicação e dados

- Autorização por instituição/grant de paciente e testes BOLA negativos.
- Cookie HttpOnly, lockout persistente, MFA TOTP opcional, startup seguro e health mínimo.
- SSRF com HTTPS/allowlist/IP público, explicação de IA por `audit_id`, minimização e circuit breaker
  compartilhado no banco.
- Terminologia clínica centralizada sem substring como match confirmado, idade derivada da data de
  nascimento, paginação e manifesto de exportação.

### Banco, qualidade e governança

- Alembic com upgrade/downgrade/check, PostgreSQL em CI e unit of work com rollback testado.
- Ruff, ESLint/React Hooks/acessibilidade, typecheck, Vitest, Playwright, cobertura de branches com gate
  de 80%, property-based testing, CodeQL, SCA, gitleaks e SBOM.
- `SECURITY.md`, `CODEOWNERS`, Dependabot, threat model, hazard log e runbooks operacionais.
- Claims corrigidos para demo educacional, compatibilidade parcial e busca lexical não validada.

## [8.6.0] - 2026-07-11

> Esta publicação histórica usou numeração incorreta. Seu conteúdo permanece preservado e não inclui
> retroativamente os hardenings acima. A linha correta e consolidada é `v0.8.6`.

### Corrigido

- Checker textual Python multiplataforma, sem executável `powershell` hardcoded.
- Dependências backend travadas e warnings de HTTP 422/TestClient corrigidos na origem.

### Alterado

- CI com backend Ubuntu/Windows, Vitest, smoke e `release-readiness`.
- Auditoria com contrato paginado, total, total de páginas e navegação no frontend.
- Política de publicação exige CI verde para o SHA final antes da tag.

### Documentação

- Auditoria prévia, rastreabilidade, transações, performance, acessibilidade e índice central.

## [0.8.5] - 2026-07-11

### Alterado

- Auditoria completa do repositório, documentação por audiência e matriz honesta de aceite.
- Filtros e paginação de eventos de auditoria executados no banco.
- Frontend responsivo por perfil, com design tokens e separação clínica/técnica.

### Corrigido

- Licença Apache-2.0, encoding UTF-8, acentuação, links e assets.
- Validações de Dose Intelligence, deduplicação psicotrópica e lifecycle de policy.
- Duplicação silenciosa de documentos clínicos.

### Evidência

- Capturas e GIFs reais, testes ampliados e baseline de performance documentado.

## [0.8.4] - 2026-07-11

### Adicionado

- Dose Intelligence rastreável com fórmula, unidade, faixa, limites e bases antropométricas.
- Psychotropic Safety Engine com sinais heurísticos amplos e revisão humana obrigatória.
- Política de prescrição separando autorização, regra regulatória, institucional, clínica e demo.
- Perfil clínico fictício de prescritores, prompts v0.8.4 e cartões clínicos/técnicos.
- Documentação aprofundada por audiência, matriz de aceite e assets renderizados no README.

### Corrigido

- Acentuação, mojibake e clareza de textos visíveis.
- Verificação de qualidade textual agora bloqueia termos sem acento nas áreas monitoradas.

### Segurança

- IA continua impedida de validar regra, alterar risco/dose ou criar bloqueio legal.
- Credenciais demo permanecem não verificadas e nenhuma consulta externa a CRM/CFM/RQE é feita.

## [0.8.3] - 2026-07-11

### Added

- Protocolos versionados em banco, execução com paciente opcional, passos
  executados e relatório persistido em `GeneratedReport` como
  `protocol_run_report`.
- Endpoints de relatório de protocolo em PDF, JSON e CSV por `run_id`, alem de
  filtro `/api/reports?target_type=protocol_run`.
- Auditoria de protocolo com filtros por protocolo, categoria, severidade,
  versão, execução, relatório, paciente, usuário, fonte, IA/fallback e data.
- Histórico clínico longitudinal com documentos, extração assistida, revisão
  humana, timeline e `PatientKnowledgeBundle` minimizado.
- Checagem com dados do paciente considerados, regra por peso, idade/faixa
  etária, altura/IMC e bundle clínico sem dado identificável por padrão.
- Regras demonstrativas para psicotrópicos, serotoninérgicos, IMAO,
  bipolaridade/mania, lítio/renal/AINEs e limiar convulsivo.
- Catálogo farmacológico ampliável com busca assistida por fonte, importação em
  lote e fila de curadoria.
- Prompts v0.8.3 por módulo em `backend/app/ai/prompts`.
- Frontend com visão clínica/tecnica, histórico/laudos no paciente, curadoria de
  medicamentos, protocolos com contexto do paciente e dashboard orientado a
  tarefa.
- Documentação por audiência, escopo médico, fluxos clínicos, IA, histórico do
  paciente, psicotrópicos e onboarding institucional.

### Security

- IA continua impedida de alterar risco, dose, status, protocolo, bloqueio ou
  decisão final.
- Dados extraidos de documentos e fontes farmacologicas ficam `pending_review`.
- Bundles enviados a IA sao minimizados e sem identificadores por padrão.
- API Key não e exposta em frontend, auditoria, relatório ou exportacao.

### Tests

- Cobertura para relatório de protocolo em `GeneratedReport`, filtros de
  auditoria, contexto de paciente em protocolo, documentos pendentes, revisão
  humana, bundle do paciente, regra por peso, IMC, psicotrópicos, IA minimizada,
  importação de catálogo e curadoria.

## [0.8.2] - 2026-07-11

### Added

- Central de Protocolos Rápidos com sete fluxos demonstrativos de urgência.
- Endpoints `/api/protocols`, detalhe, execução, explicação, evidência, relatório,
  PDF e exportação JSON/CSV por evento.
- Execução auditada `protocol.run` com contexto mínimo, flags e cálculos
  demonstrativos.
- Tela **Protocolos** no frontend com filtros, passos, contexto, evidências,
  explicação e exportações.
- Docs de arquitetura de protocolos, política de fontes, UX, quickstart,
  troubleshooting, jornada inicial e benchmark v0.8.2.

### Changed

- README raiz reestruturado como guia de produto, arquitetura, módulos, setup,
  uso inicial, screenshots e limites.
- Sidebar e health visual atualizados para v0.8.2.
- Frontend recebeu polish em botões, campos, loading, empty states, layout,
  dashboard e textos visíveis.
- Roadmap reposicionado para v0.9.0 como próxima etapa principal.

### Security

- IA em protocolos é apenas explicativa e não altera passos, dose, fonte ou
  decisão.
- Protocolos mantêm aviso educacional e exigem julgamento humano.
- Eventos de protocolo registram `secret_logged=false`.

### Tests

- Cobertura para listagem, detalhe, validação de contexto, execução, auditoria,
  relatório, exportações e explicação fallback de protocolos.

## [0.8.1] - 2026-07-10

### Added

- `/api/health` com versão, ambiente, banco e status de IA sem segredos.
- Painel de saúde de IA com provider, cache, fallback, circuit breaker e histórico recente.
- Retry/backoff para falhas transitórias de IA externa e circuit breaker simples.
- Scripts `setup-dev.ps1`, `dev.ps1`, `reset-demo-db.ps1` e `check-install.ps1`.
- Relatórios com painel de detalhe, JSON, regeneração de PDF, timeline e evidências.
- Docs de setup, registro de prompts e benchmark SafeDose v0.8.1.

### Changed

- README virou página de produto/portfólio da versão atual.
- Sidebar e dashboard exibem versão v0.8.1 e atalhos de fluxo.
- Importações usam editor de payload recolhível e linguagem de exemplo de teste.
- Medicamentos ganharam filtros e textos visíveis revisados.
- Deduplicação/reconciliação reconhecem aliases brasileiros de dipirona/metamizol.
- Condições importadas podem ser aplicadas aos campos clínicos estruturados adequados.
- PDF evita substituição destrutiva de acentos suportados por `cp1252`.

### Security

- Identificadores aceitos por reconciliação são salvos com hash/máscara.
- Health e histórico de IA não expõem API Key ou segredo.
- Fallback determinístico permanece disponível quando provider externo falha.

### Tests

- Cobertura para health, retry, circuit breaker, aliases de dipirona e identificador mascarado.

## [0.8.0] - 2026-07-10

### Added

- Motor central de relatórios em `backend/app/reports`.
- `ReportEvidenceBundle` versionado, serializável e com hash estável.
- `GeneratedReport` para histórico de relatórios gerados, hash de arquivo,
  template, provider/modelo e fallback.
- Relatório técnico de prescrição, orientações ao paciente, relatório de
  reconciliação clínica e relatório de auditoria.
- Exportações JSON/CSV para prescrições, importações, auditoria e relatórios.
- `AIReportComposer` com prompt versionado, JSON validado por Pydantic e fallback
  determinístico.
- Tela **Relatórios** no frontend.
- Auditoria avançada com filtros, busca textual, exportação, PDF, detalhe,
  timeline e evidências da decisão.
- Botões de relatório, exportação, evidências e timeline na checagem de prescrição.
- Botões de relatório e exportação na reconciliação clínica.

### Changed

- Frontend usa lazy loading por rota para reduzir o chunk inicial do Vite.
- Auditoria de checagem inclui princípio ativo, fonte, jurisdição, validação e
  eventos `prescription.alert_fired`.
- API versionada como `0.8.0`.

### Security

- Payload enviado a IA externa para relatórios é minimizado e não envia dados
  identificáveis por padrão.
- Narrativa de IA não pode retornar campos reservados nem citar `source_id`
  inexistente; caso ocorra, o backend usa fallback.
- Exportações e auditorias registram `secret_logged=false` e não incluem API Key.

### Tests

- Backend ampliado para 69 testes.
- Cobertura de PDF, preview, JSON/CSV, histórico `GeneratedReport`, permissões e
  rejeição de fonte inventada por IA em relatório.
- `npm run build` passa sem aviso de chunk maior que 500 kB.

## [0.7.1] - 2026-07-07

### Added

- Tela **IA** para configurar provider, API Key, Base URL, modelo, chamadas externas e teste de conexão.
- Modelos `AIProviderCredential`, `AIProviderSettings`, `AIProviderModelCache` e `AIConfigurationAuditLog`.
- Listagem dinâmica de modelos com cache de 24 horas e refresh manual.
- Serviço central de configuração de IA usado pela explicação assistida e pelo `MedicationCounselingExtractor`.
- Script `scripts/check-text-quality.ps1` para detectar mojibake, `.env.example` comprimido e Markdown problemático.
- Documentação de configuração de provider, seleção de modelos e tratamento seguro de API Key.
- Documentos de importação clínica assistida, cenários FHIR, revisão humana e auditoria SafeDose/RicoToro.
- Roadmap de protocolos rápidos/emergência como lacuna futura, sem implementação clínica nesta versão.

### Changed

- README, roadmap e documentos centrais revisados para português correto e linguagem mais profissional.
- `.env.example` reorganizado em blocos com variáveis de IA, criptografia e providers.
- Importação/reconciliação clínica documentada como fluxo assistido com revisão humana avançada.
- O fallback determinístico permanece padrão e é acionado quando IA externa está indisponível.

### Security

- API Key nunca é retornada pela API, não é salva em `localStorage` e não entra na auditoria.
- Chaves persistidas usam criptografia com `PRESCRIPTA_CONFIG_ENCRYPTION_KEY`.
- Ambiente local sem chave de criptografia usa armazenamento em memória para credenciais via UI.
- Apenas `admin` salva, apaga, testa ou ativa provider/modelo.

### Tests

- Backend ampliado para 64 testes.
- Cobertura de chave mascarada, bloqueio de chamadas externas, uso do modelo selecionado,
  cache de modelos, modelo customizado e qualidade textual básica.

## [0.7.0] - 2026-07-07

### Added

- `MedicationCounselingSummary` com fonte, jurisdição, evidência extraída, cache e revisão humana.
- `MedicationCounselingExtractor` com providers GPT/Gemini/Llama/fallback e JSON validado por Pydantic.
- Taxonomia controlada de efeitos adversos e orientações práticas.
- Seeds demonstrativos de tansulosina, sertralina/ISRS e lítio demo.
- `PatientFunctionalProfile` com direcao, maquinas, altura, quedas, turno, alcool e alta atencao.
- Modo sem histórico com dados faltantes e pergunta mínima contextual.
- Cards de orientação ao paciente, contexto funcional, dados faltantes e resumo prático na checagem.
- Reconciliação clínica granular com badges, decisão por item e aceite seguro de itens sem conflito.
- Endpoints de counseling, perfil funcional e reconciliação granular.

### Changed

- Explicacao assistida inclui secao `Como explicar ao paciente` baseada no counseling ja validado no payload.
- Importacoes clínicas mantem aceite/rejeicao de lote e ganham revisão campo a campo.
- Roadmap atualizado para v0.8.0 relatórios/exportacao/auditoria, v0.9.0 Docker/PostgreSQL/deploy e v1.0.0 portfolio.

### Security

- Geração por IA/fallback fica `pending_review` e não aparece como validada.
- IA não altera status, risco, bloqueio, dose crítica ou recomendação final.
- Decisoes granulares, revisão de resumo e perfil funcional geram auditoria.

### Tests

- Backend ampliado para 58 testes.
- Mantidos testes antigos de v0.6.0.

## [0.6.0] - 2026-07-03

### Added

- Plano de exposicao medicamentosa com dose diaria, dose acumulada, duracao, uso continuo e monitoramento.
- Perfil ADME/farmacocinetico/farmacodinamico e cautelas renal/hepatica por nivel.
- Vocabulario `mental_health` e `reproductive_gynecologic`.
- Regra demonstrativa rifampicina/rifabutina + contraceptivo hormonal.
- Identificadores de paciente com hash/mascara e matching com revisão humana.
- Camada `backend/app/integrations` com ports, adapters FHIR/JSON/CSV/mock e mappers.
- Fluxo de importacoes clínicas `pending_review`, aceite/rejeicao, consentimento e auditoria.
- Endpoint `POST /api/cds/prescription-check`.
- Tela de Importacoes Clínicas e painel CDS API.

### Security

- Sem scraping, sem credenciais de portais e sem integração hospitalar real.
- IA permanece apenas explicativa e não altera decisão determinística.

## [0.5.0] - 2026-07-03

### Added

- `ActiveIngredient`, `DrugProduct`, `MedicationKnowledgeSource` e `ClinicalVocabulary`.
- Busca por princípio ativo ou alias comercial.
- Lookup assistido Anvisa/DCB.
- Seed BR com dipirona, ibuprofeno e nimesulida.
- Aliases Novalgina, Anador, Dorflex, Neosaldina e Lisador resolvendo para dipirona.
- Frontend com busca de catálogo, painel Anvisa/DCB, badges de fonte e selects clínicos controlados.
- RAG com metadados de fonte, jurisdição, tipo de evidência e status de validação.
- Documentação de fontes brasileiras, politica de conflito e interoperabilidade futura.

### Changed

- `MedicationModel` ganhou campos de princípio ativo, aliases, fonte, jurisdição, status, concentração e forma farmacêutica.
- Campos clínicos genéricos são normalizados para códigos controlados.
- Compatibilidade e grafo clínico exibem labels humanos.
- IA explicativa menciona fonte/jurisdição e trata fontes internacionais como secundárias no contexto BR.

### Security

- IA segue sem alterar status, risco, bloqueio, dose ou recomendacao.
- Sem scraping agressivo.
- Sem integração hospitalar real nesta versão.

## [0.4.0] - 2026-07-02

### Added

- Perfil clínico inteligente.
- Triagem rápida com auditoria.
- Dose acumulada, duração e compatibilidade paciente-medicação.
- RAG clínico demonstrativo.
- Clinical Context Graph.
- Alternativas avaliadas pelo motor de risco.
- Script Windows de execução local.

## [0.3.0] - 2026-07-02

### Added

- IA explicativa para alertas gerados por regras deterministicas.
- Endpoint protegido e fallback determinístico.
- Painel "Explicar com IA".
- Documentação, benchmark e assets de apresentacao.

## [0.2.0] - 2026-07-02

### Added

- Autenticacao JWT.
- Perfis `admin`, `médico`, `enfermagem` e `auditor`.
- Gestao de usuários.
- Auditoria com usuário responsável.

## [0.1.0] - 2026-07-02

### Added

- Backend FastAPI.
- Frontend React.
- CRUD básico de pacientes e medicamentos.
- Motor determinístico inicial.
- Auditoria, testes, documentação e CI.
