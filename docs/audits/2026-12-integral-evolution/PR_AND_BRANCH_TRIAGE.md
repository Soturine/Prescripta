# Pull requests e branches

Consultado em 2026-12-30, com nove pull requests abertos. Depois da publicação da 1.2.0, os cinco que
restavam (#37, #39, #40, #41 e #42) foram resolvidos juntos no mesmo dia.

| PR | Decisão | Motivo |
| --- | --- | --- |
| #82, 32 dependências do backend | Integrado | Suíte nos dois bancos, auditoria de pacotes sem achados |
| #76, 12 dependências da interface | Integrado | Tipos, testes, E2E e `npm audit` sem achados |
| #78, 3 ações da CI | Integrado | SHA de cada ação conferido com a tag publicada |
| #80, revisão adaptativa (rascunho) | Substituído pelo mapa abaixo | O método foi aplicado. O arquivo original marca tudo como não executado e não deve virar documento vivo nesse estado |
| #37, websockets 17 | Integrado após a 1.2.0 | Versão 17.4. Conexão real testada com os três modos do uvicorn; a aplicação não usa WebSocket |
| #39, TypeScript 7 | Substituído por TypeScript 6.0 | O `typescript-eslint` aceita só versões abaixo de 6.1. O Dependabot ignora o 7 até isso mudar |
| #40, plugin React 6 | Integrado após a 1.2.0 | Versão 6.4.0, junto com o Vite 8 |
| #41, Vite 8 | Integrado após a 1.2.0 | Versão 8.4.6. O `esbuild` e seu script de instalação saíram do projeto |
| #42, lucide-react 1.x | Integrado após a 1.2.0 | Versão 1.96.0. Os 90 ícones usados foram comparados: 16 mudaram pouco de traço, nenhum de significado |

## Cenários propostos no #80

| Cenário | Estado | Onde |
| --- | --- | --- |
| Falta de dose, unidade ou contraindicação leva à abstenção | EXECUTED | `test_risk_engine.py`, `test_clinical_decision_orchestrator.py` |
| Dose alterada ou fonte inexistente é recusada | EXECUTED | `test_dose_dimensions_v087.py`, controles NC-02 e NC-04 |
| Paráfrase com a mesma fonte e quantidade é aceita | PARTIAL | Só a narrativa determinística e respostas sintéticas; nenhum modelo real foi avaliado |
| Coorte comparada com referência independente | EXECUTED | `test_causal_reference_v093.py` |
| Consulta entre instituições negada; fonte vencida impede resultado favorável | EXECUTED | `test_api_surface.py`, `test_clinical_decision_orchestrator.py` |
| Instrução dentro de documento não é obedecida | EXECUTED | `test_evidence_agent_v093.py`, `test_research_v092_governance.py` |
| Corrida que aceita repetição (200) ou conflito (409), com estado conferido | EXECUTED | `test_cds_idempotency_concurrency_pg.py` |
| Revisão científica ou clínica por especialista | NOT_RUN | Depende de pessoas externas |
