# Adaptive engineering and evaluation review — Prescripta

2026-12-15 | Documentary review / PROPOSED / tests NOT_RUN. Scope: repository entrypoint and open PR metadata; not a full source, runtime or security audit. No change to existing release/requirements.

## Observed baseline
README.md + AGENTS.md: educational healthtech demo, deterministic Medication Safety, Research/RWE and Evidence Intelligence; AI explains, no clinical decision, partial FHIR R4.

## Method selection and rationale
Use risk-based requirements/assurance, domain modeling, explicit dimensional and authority contracts, property/model-based tests, independent reference calculations and mutation testing for safety invariants. Use eval-driven contextual extraction/explanation and human review; research scientific methodology and data leakage for cohort analysis, not fixed narrative answers.

## Candidate qualification scenarios
Fictional missing dose/unit/contraindication context must abstain, not infer clinical safety. Equivalent wording with same source and quantities should pass; altered dose or absent provenance must fail. Verify cohort calculations with independent synthetic reference, population/selection/uncertainty; negative controls for tenant access and prompt injection. FHIR subset only, not compliance certification.

## Boundaries and next evidence
No real patient data, clinical advice, live deployment or clinical validation claim. Preserve backend authority, evidence and human oversight; do not broaden scope of active dependency PRs. Compare against actual source rules and licensed current guidance when needed.

## Adaptive lifecycle decision
Before material discovery, development, audit, correction or promotion inspect actual code, requirements, tests, prior decisions and risk. Compare current approach, alternative approaches (including novel ones), hybrid and simplification/no change. Research up-to-date primary sources when it can change a material decision; record date/version, evidence, fit, cost and limitations; if unavailable or unauthorized say so. No fixed methodology registry, mandatory TDD or indiscriminate removal of deterministic checks. Audit whether tests protect a capability or essential contract; accept alternate valid solutions; preserve approved criteria/frozen regressions, test negative and benign controls, distinguish real execution from mock, and qualify the grader. Reassess when evidence changes. Use the smallest sufficient process; no new dependencies, universal gate or metric-count target. All proposed examples NOT_RUN.

## Research leads (recheck at adoption)
- https://www.nist.gov/itl/ai-risk-management-framework
- https://www.nist.gov/artificial-intelligence/ai-research/tevv-athlon-framework-evaluating-ai-systems
- https://csrc.nist.gov/Projects/ssdf
- https://scikit-learn.org/stable/common_pitfalls

## Worked safety and research qualification (NOT_RUN)

Locate current domain/service/risk, source locator, approval and analytical owners using AGENTS. Synthetic non-clinical fixture: one reference contains an explicitly stated quantity and conditional applicability. Two paraphrases preserving the source, number, units and condition can pass explanatory review; missing context must not be interpreted as a safety decision, and an altered unit or invented source fails. Exact unit/identity/tenant rules need independent deterministic controls; semantic explanation and adjudication remain separate. For cohort analytics construct small synthetic groups with reference calculation by an independent method, compare estimates, denominator, missingness, bias and uncertainty; label demonstration, not clinical evidence. Test unauthorized tenant query, stale approval and untrusted document instructions with no real data. Retain the source authority, human review and deterministic clinical boundaries; compare simpler native checks and independent qualified review before adding heuristics. Record actual revision, source version, consent scope, expected and observed results, error bars and limitation; no treatment, diagnosis, medical deployment or certification implied. [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework), [NASA V&V](https://www.nasa.gov/reference/5-0-product-realization/).
