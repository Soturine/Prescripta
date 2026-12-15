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

### Auditoria da evidência de segurança e da fronteira de avaliação (2026-12-15)

1106 blobs inventariados na baseline `c8e3679e69efd58578fae079d5793310e284088c`; revisão seletiva de [backend/tests/test_cds_contract_hardening.py](https://github.com/Soturine/Prescripta/blob/c8e3679e69efd58578fae079d5793310e284088c/backend/tests/test_cds_contract_hardening.py). O código de teste já exige conflito 409 quando apresentações são ambíguas, ausência de auditoria indevida, observações recebidas mas não avaliadas explicitamente, limites de lista, replay/conflito de idempotência com um registro de auditoria, e impossibilidade de evaluated_no_issue diante de observações não avaliadas. Preservar esses contratos e o limite clínico; não confundir dados sintéticos/testes com validação médica.

**Achado metodológico:** o teste de corrida permite replay 200 ou conflito 409 conforme identidade/estado, verificando consequência no banco; esse é um modelo de oráculo que admite trajetórias contratuais legítimas. Não substituir pela exigência de resposta única arbitrária. Por outro lado, 200 ou 409 não são por si só evidência suficiente: corpo, escopo, identidade, ausência de efeito indevido e necessidade de revisão humana são relevantes.

**Plano por camada:** (1) inventariar testes já existentes de idempotência, acesso, provenance, hardening e pesquisa antes de criar novos; (2) propriedades para entradas malformadas, unidades e identidade, persistência e auditoria, integração concorrente no banco suportado; (3) comparações diferenciais apenas com referência clínica versionada e autorização apropriada; (4) evals de explicação por factualidade, citações, incerteza, negação, ambiguidades e omissões, sem obrigar frase literal; (5) revisar o protocolo científico de pesquisa separadamente da lógica assistencial, com especialistas e dados sintéticos/adequadamente autorizados. Controle de falso seguro: saída convincente com dado não avaliado não recebe aprovação; alternativas semanticamente válidas, mantendo fatos e alertas, não são reprovadas por estilo. Não criar regras médicas ou alvos numéricos nesta PR, nem promover automação de decisão. Consultar atualizações primárias de segurança, padrões de dados e avaliação clínica quando a decisão exigir, com revisão humana qualificada. Referência de processo: [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework). Nenhum teste executado, nenhuma evidência clínica reavaliada, sem alteração de runtime. NOT_RUN.
