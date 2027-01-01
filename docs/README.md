# Documentação do Prescripta

O sistema é demonstrativo, usa dados sintéticos e não deve ser usado em atendimento real.

## Começar

- [Início rápido](setup/quickstart.md), [instalação local](getting-started/local-setup.md) e
  [solução de problemas](setup/troubleshooting.md)
- [Primeira visita guiada](product/first-run-user-journey.md) e [demonstração no navegador](product/browser-demo.md)
- [Guías esenciales en español](es/README.md)

## Usar

- [Guia do usuário](user-guide/README.md), por tarefa, com [glossário](user-guide/glossary.md)
- Por público: [quem avalia](audiences/for-laypeople-and-evaluators.md), [médicos](audiences/for-physicians.md),
  [enfermagem](audiences/for-nursing.md), [auditoria](audiences/for-auditors.md),
  [TI e integrações](audiences/for-it-and-integrations.md) e [desenvolvimento](audiences/for-developers.md)

## Entender o produto

- [Visão geral](product/product-overview.md) e [tour](product/product-tour.md)
- [Matriz de capacidades](product/capability-matrix.md): o que existe, o que é parcial e o que não existe
- [Limitações conhecidas](product/known-limitations.md), [escopo médico](product/medical-scope-and-limitations.md) e
  [roadmap](ROADMAP.md)
- [Fluxos clínicos](product/clinical-workflows.md), [agenda e atendimento](product/clinic-operations.md) e
  [histórico e documentos](product/patient-history-and-documents.md)
- [Referências externas](benchmark/external-references-2026-12.md) e
  [plataformas para clínicas](benchmark/saas-platform-landscape.md) e
  [operação de um SaaS de saúde](benchmark/operational-readiness-2027-01.md)

## Áreas

- **Segurança de medicamentos:** [motor de risco e regras](clinical-rules/risk-engine.md),
  [dose](clinical/dose-intelligence.md), [farmácia](clinical-workflows/pharmacy-workflow.md),
  [enfermagem](clinical-workflows/nursing-protocol-prescribing.md) e
  [protocolos rápidos](protocols/emergency-protocols-architecture.md)
- **Catálogo:** [importar a lista DCB](data/anvisa-dcb-import-strategy.md),
  [normalização](data-quality/deduplication-and-normalization.md) e [busca educacional](rag/clinical-rag.md)
- **Evidências:** [visão geral](evidence/README.md)
- **Pesquisa:** [visão geral](research/README.md) e [guia por tarefa](user-guide/research/README.md)
- **IA:** [configuração](ai/provider-configuration.md), [explicação](ai/ai-explainer.md),
  [tarefas](ai/task-router.md), [fluxos com etapas](ai/agentic-research-workflows.md) e [avaliação](ai/evals.md)
- **Interoperabilidade:** [conectar outro sistema](interoperability/connecting.md),
  [pacotes e extensões](interoperability/extending.md) e [arquitetura](interoperability/architecture.md)
- **Relatórios e auditoria:** [relatórios](reports/README.md) e [auditoria](auditing/README.md)

## Desenvolver

- [Arquitetura](architecture/overview.md), [decisões](architecture/decisions.md),
  [transações](architecture/transaction-boundaries.md), [JSON canônico](architecture/canonical-json-and-provenance.md) e
  [grafo de contexto](architecture/clinical-context-graph.md)
- [Contrato da API](api/README.md)
- [Frontend](frontend/architecture.md), [design system](frontend/design-system.md),
  [navegação](frontend/information-architecture.md) e [idiomas](frontend/internationalization.md)
- [Níveis de validação](testing/validation-levels.md), [CI e release](testing/ci-and-release-gates.md) e
  [leitura de documentos](validation/document-reading.md)
- [Dependências](dependencies/dependabot-policy.md), [scripts de instalação](security/package-install-scripts.md) e
  [imagens da documentação](assets/README.md) e [vídeos narrados](../media/README.md)

## Operar

- [Operações](operations/README.md): instalar, copiar, restaurar, várias organizações, mensagens, assinatura e incidentes
- [Modelo de ameaça](security/threat-model.md), [perigos clínicos](security/clinical-safety-hazard-log.md),
  [autenticação e perfis](security/authentication-and-roles.md), [privacidade e LGPD](security/privacy-and-lgpd.md),
  [rede de saída](security/outbound-network.md) e [riscos aceitos](security/accepted-risks.md)
- [Desempenho medido](performance/http-benchmark.md) e [consultas ao banco com histórico grande](performance/server-queries.md)
- [Releases](releases/README.md), registro [da v2.0.1 em diante](audits/v2.1/README.md) e [até a v2.0.0](audits/saas-evolution/README.md)

**Regra de autoridade:** LLMs propose. Deterministic systems calculate. Humans approve. Sources substantiate.
