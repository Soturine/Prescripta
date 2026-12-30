# Pull requests e branches

Consultado em 2026-12-30, com nove pull requests abertos.

| PR | Decisão | Motivo |
| --- | --- | --- |
| #82, 32 dependências do backend | Integrado | Suíte nos dois bancos, auditoria de pacotes sem achados |
| #76, 12 dependências da interface | Integrado | Tipos, testes, E2E e `npm audit` sem achados |
| #78, 3 ações da CI | Integrado | SHA de cada ação conferido com a tag publicada |
| #80, revisão adaptativa (rascunho) | Substituído pelo mapa abaixo | O método foi aplicado. O arquivo original marca tudo como não executado e não deve virar documento vivo nesse estado |
| #37, websockets 17 | Adiado | Dependência opcional do servidor; a aplicação não tem WebSocket e a troca não corrige falha de segurança |
| #39, TypeScript 7 | Bloqueado | O `typescript-eslint` em uso aceita só versões abaixo de 6.1 |
| #40, plugin React 6 | Adiado | Exige Vite 8 |
| #41, Vite 8 | Adiado | Versão maior, sem falha de segurança que a justifique agora; deve entrar junto com #40 |
| #42, lucide-react 1.x | Adiado | Versão maior de ícones; pede revisão visual de todas as telas |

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
