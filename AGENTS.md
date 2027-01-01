# AGENTS.md

Guia para agentes e colaboradores que forem evoluir o Prescripta.

## Layout

- `backend/app/domain`: entidades, enums e objetos de resultado.
- `backend/app/services`: regras determinísticas, contexto clínico, alternativas e serviços de aplicação.
- `backend/app/services/ai_settings.py`: configuração central de IA, credenciais, modelos e chamadas externas.
- `backend/app/services/ai_explainer.py`: camada explicativa; não decide risco.
- `backend/app/services/medication_counseling_extractor.py`: extrator IA/RAG de resumo prático; usa apenas fonte recuperada.
- `backend/app/services/medication_counseling_service.py`: cache, geração e revisão humana de orientações ao paciente.
- `backend/app/services/patient_counseling_service.py`: orientações, modo sem histórico e pergunta contextual.
- `backend/app/services/portal_access.py`, `portal_self.py` e `portal_content.py`: conta e vínculos do paciente, o que ele
  faz sozinho e o que a equipe libera. O portal nunca lê o prontuário direto.
- `backend/app/services/message_outbox.py` e `message_channels.py`: caixa de saída e canal, só simulado.
- `backend/app/services/finance_ledger.py`, `finance_receivables.py`, `finance_payables.py` e `finance_control.py`: livro da
  clínica. Lançamento não se altera: corrija com lançamento novo. Valor é inteiro na menor unidade.
- `backend/app/services/subscription_service.py` e `billing_providers.py`: assinatura paga a quem opera. Simulada, ou
  Stripe só com chave de teste (`stripe_billing.py`); chave de produção é recusada. Não
  consulte o financeiro da clínica daqui, nem o contrário.
- `backend/app/services/stock_service.py`: insumos por lote; separado do cadastro de medicamentos.
- `backend/app/services/patient_functional_profile.py`: perfil funcional do paciente.
- `backend/app/services/comparative_analytics_service.py`: cálculos comparativos determinísticos,
  PSM/IPTW experimentais e diagnósticos; IA não calcula.
- `backend/app/services/research_query_service.py`: preview/execução humana NL→SQL default-off,
  restrito a AST e views agregadas escopadas.
- `backend/app/services/literature_copilot_service.py`: extração e síntese proposal-only com
  fonte/locator e isolamento de prompt injection.
- `backend/app/services/adverse_effect_taxonomy.py`: taxonomia controlada de efeitos adversos.
- `backend/app/services/emergency_protocol_service.py`: protocolos rápidos demonstrativos; IA só explica e execução sempre audita.
- `backend/app/reports`: motor de relatórios, EvidenceBundle, PDF simples, exportações JSON/CSV, narrativa controlada por IA e auditoria.
- `backend/app/reports/templates.py`: modelos e instruções versionadas de relatórios; não podem permitir decisão clínica pela IA.
- `backend/app/integrations`: adapters, mapeamento, consentimento e auditoria de importações clínicas.
- `backend/app/integrations/services/clinical_reconciliation_service.py`: reconciliação granular por item.
- `backend/app/knowledge`: RAG educacional com busca textual e normalização.
- `backend/app/api/routes/settings.py`: endpoints de configuração de IA.
- `backend/tests`: testes unitários e de API.
- `frontend/demo`: demonstração no navegador; adapta o Python ao navegador sem copiar regra clínica.
- `frontend/src/pages`: telas de navegação.
- `frontend/src/pages/AISettings.tsx`: tela de configuração de IA.
- `frontend/src/pages/Protocols.tsx`: central de protocolos rápidos/emergência.
- `frontend/src/portal`: aplicativo do paciente; não conhece a sessão nem o menu da equipe.
- `frontend/src/components`: componentes reutilizáveis.
- `frontend/src/i18n`: resolução de locale e catálogos estáticos PT-BR/EN-US/ES-ES.
- `frontend/src/services`: cliente HTTP e integração com API.
- `compose.yaml`: stack reprodutível com PostgreSQL, migration, backend e frontend.
- `scripts`: utilitários locais.
- `docs`: documentação de arquitetura, produto, regras clínicas, segurança e releases.

## Instalação

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend
npm install
```

## Testes

```powershell
cd backend
..\.venv\Scripts\python -m pytest
```

```powershell
cd frontend
npm run build
```

## Lint

```powershell
cd backend
..\.venv\Scripts\python -m ruff check . --no-cache
```

```powershell
cd frontend
npm run lint
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check-text-quality.ps1
```

## Convenções

- Use TypeScript estrito no frontend.
- Use os níveis de validação de `docs/testing/validation-levels.md`; reserve suítes completas para o release candidate.
- O smoke de containers valida build, migração, health e hardening; não deve duplicar toda a suíte da aplicação.
- Mantenha PT-BR, EN-US e ES-ES equivalentes e preserve o fallback PT-BR.
- Não traduza códigos, unidades, enum canônico, identificadores de fonte ou valores persistidos.
- Não exiba raw enum ao usuário; mapeie-o para rótulo localizado sem mudar a semântica.
- Use terminologia clínica revisada e mantenha glossário para termos ambíguos.
- Preserve a identidade healthtech light-first e os componentes de domínio; evite template administrativo genérico.
- Não crie ilustrações SVG geométricas customizadas. Assets devem ser locais, licenciados, atribuídos e registrados no manifesto.
- Use Pydantic para contratos de API e SQLAlchemy para persistência.
- Não misture regra de negócio com componentes React.
- Não implemente regra de risco diretamente em rota FastAPI; use `backend/app/services`.
- Não implemente regra decisória no frontend.
- Backend é a fonte real de autorização; frontend pode esconder menus, mas nunca substituir checagem de perfil.
- Não registre senha, API Key ou segredo em auditoria, log ou payload de resposta.
- API Key de IA nunca deve ser salva em `localStorage`.
- Apenas `admin` pode salvar, apagar, testar ou ativar provider/modelo de IA.
- Médicos, enfermagem e auditoria podem ver status de IA, mas nunca a chave.
- IA deve apenas explicar alertas, extrair/classificar com fonte e resumir conteúdo recuperado.
- IA em relatórios deve atuar apenas como compositora narrativa sobre `ReportEvidenceBundle`.
- IA em protocolos deve explicar apenas a estrutura enviada e nunca criar etapa, dose, fonte ou conduta.
- Nunca permita que IA altere status, risco, bloqueio, dose crítica ou recomendação final.
- Nunca envie CPF, CNS, telefone, endereço, e-mail ou identificador real para IA externa em relatórios.
- Rejeite narrativa de relatório se a IA retornar campo reservado ou `source_id` inexistente.
- Relatórios e exportações devem registrar auditoria, hash do bundle, provider/modelo e fallback.
- Resumos práticos gerados por IA/fallback devem retornar JSON validado e permanecer `pending_review` até revisão humana.
- Perfil funcional e modo sem histórico orientam cautelas práticas, mas não bloqueiam prescrição automaticamente.
- Reconciliação clínica granular deve registrar aceite/rejeição por item e não alterar dado importado sem decisão humana.
- Preserve fallback determinístico quando não houver chave, chamadas externas estiverem desabilitadas ou provider externo falhar.
- RAG interno não decide risco, não substitui bula validada e deve permanecer marcado como educacional/pendente quando aplicável.
- Para contexto brasileiro, priorize Anvisa/Bulário/DCB e marque fonte, jurisdição e status de validação.
- Fontes internacionais são secundárias no contexto BR e devem ser explicitamente identificadas.
- Não implemente scraping agressivo de Anvisa, hospitais ou portais.
- Não implemente integração hospitalar real sem API oficial, contrato, segurança e LGPD.
- Alternativas terapêuticas devem vir da base cadastrada e passar pelo motor de risco antes de aparecerem.
- Triagem rápida não deve apagar histórico clínico existente sem auditoria.
- Atualize documentação quando alterar comportamento de produto, API, regra clínica, segurança ou configuração.
- Atualize `CHANGELOG.md` em mudanças relevantes.
- Não versionar `.env`, bancos locais, caches, `node_modules` ou `dist`.
- Não usar dados sensíveis reais em seeds, testes ou exemplos.
- Não guardar número de cartão, não mover dinheiro real, não definir preço real e não simular documento fiscal.
- Não distribuir conteúdo completo/licenciado de SNOMED CT, LOINC, RxNorm, ICD, ATC ou Athena;
  registre licença/checksum e importe apenas artefato autorizado fornecido pelo operador.
- Busca terminológica e IA apenas sugerem mappings; aprovação exige revisão humana independente.
- Declare o adapter como `OMOP CDM 5.4 parcial` até DQD, Achilles/ATLAS e compatibilidade externa
  serem efetivamente executados e evidenciados.
- Preserve `*_source_value`, use conceito 0 para não mapeado e falhe fechado em mapping ambíguo,
  inválido, não Standard ou de domínio incompatível.
- Imagens de aplicação devem rodar sem root, sem socket Docker, com bases por digest e mínimo privilégio.
- Antes de release, faça uma validação completa no RC, verifique CI/Security/containers, reconsulte dependências e publique tag/release a partir do SHA validado.

## Commits

Use Conventional Commits:

- `feat(backend): ...`
- `feat(frontend): ...`
- `test(backend): ...`
- `docs: ...`
- `ci: ...`
- `chore(release): ...`
