# Visão geral da arquitetura

O Prescripta é um monorepo com API FastAPI, aplicação React/TypeScript e persistência SQLAlchemy. PostgreSQL é o alvo operacional da stack Compose; SQLite e auto-seed existem apenas para desenvolvimento local e demonstração.

## Camadas

- `backend/app/domain`: contratos de domínio, decisões, dose, paciente e medicamento;
- `backend/app/services`: regras determinísticas, autorização, agenda, prontuário, portal, financeiro, estoque, pesquisa,
  evidência e [tarefas de IA](../ai/task-router.md);
- `backend/app/repositories`: queries, paginação, instituição e escopo por objeto;
- `backend/app/reports`: EvidenceBundle, snapshot, PDF/JSON/CSV e narrativa controlada;
- `backend/app/integrations`: importação e exportação FHIR, CDS Hooks, consentimento e reconciliação;
- `backend/migrations`: esquema do PostgreSQL em uma migração Alembic; as próximas partem dela;
- `frontend/src`: shell responsivo, páginas, contratos, sessão e cliente HTTP;
- `frontend/src/i18n`: resolução de locale e catálogos em português, inglês e espanhol;
- `frontend/src/portal`: aplicativo do paciente;
- `compose.yaml`: PostgreSQL, migração one-shot, backend e frontend sem root.

## Fluxo de decisão

```text
request tipado
  → capacidade + instituição + relação/purpose por paciente
  → paciente/medicamento resolvidos no servidor
  → motores determinísticos + dose + psychotropic + policy
  → ClinicalDecisionEnvelope + coverage + abstention
  → snapshot canônico + hash + eventos na mesma transação
  → apresentação localizada, relatório ou explicação por audit_id
```

`ClinicalDecisionOrchestrator` é a agregação autorizada de status. CRITICAL ou hard block vence indicação favorável; cobertura insuficiente nunca vira verde. Override cria outro evento e não reescreve a decisão. Locale traduz apresentação, nunca valor canônico, unidade, código ou autorização.

## Banco

Fora do ambiente local, o esquema vem do Alembic e a API só inicia na revisão esperada. No SQLite local, as tabelas vêm dos
modelos. Um arquivo de outra versão é recusado com uma mensagem que indica `python scripts/prescripta.py reset-demo`, que
recria os dados fictícios. Commit, rollback e auditoria seguem as [fronteiras transacionais](transaction-boundaries.md).

## Agenda e documentos

```text
agendamento ──chegada──> atendimento ──vínculo de até 12 h──> prontuário ──> checagem
laudo PDF ──processo isolado──> itens com trecho ──revisão humana──> contexto aceito ──┘
```

A agenda grava em tabelas próprias e não escreve decisão clínica. O contexto usado pela checagem lê
apenas itens de laudo aceitos. Detalhes em [agenda](../product/clinic-operations.md) e
[documentos](../product/patient-history-and-documents.md).

## Runtime em containers

```text
navegador → nginx sem root :8080 → FastAPI sem root :8000 → PostgreSQL interno
                                      ↑
                                migrate one-shot
```

As imagens têm bases fixadas por digest e builds multi-stage. O runtime usa filesystem somente leitura, `tmpfs`, `cap_drop: ALL`, `no-new-privileges`, healthchecks e limites. `/api/health` indica processo vivo; `/api/ready` confere banco e versão do esquema e libera o tráfego. Nenhum dos dois depende de provedor de IA. O socket Docker não é montado nos serviços.

## Segurança e consistência

O backend é a fonte real de autorização. Sessão usa cookie HttpOnly; login tem bloqueio persistente e segundo fator TOTP opcional. Produção falha no startup com segredo demo, SQLite, auto-seed, CORS local ou criptografia ausente para IA externa. Relatórios verificam o hash do snapshot imutável. Estado do circuit breaker de IA fica no banco para compartilhamento entre workers.

## Três pilares

```text
Medication Safety       Research & RWE              Evidence Intelligence
regras determinísticas  protocolo/versionamento     fontes e vínculos
dose/workflows           cohort DSL + attrition      concept sets/provenance
decisão + snapshot       aggregates + snapshot       AI Task Router controlado
             └──────── JSON canônico, auditoria e autorização ────────┘
```

Research usa somente dados sintéticos, saída aggregate-first e definições revisadas imutáveis. IA propõe estruturas e explicações; nunca executa consulta, conta pacientes, modifica objeto ou decide validade.

## Limites

O projeto é educacional, sem validação clínica ou regulatória. Adapters têm compatibilidade parcial. Busca lexical não é RAG validado. OIDC/BFF, WORM, DLP, pentest, validação de rulesets, validade epidemiológica e operação institucional continuam externos.
