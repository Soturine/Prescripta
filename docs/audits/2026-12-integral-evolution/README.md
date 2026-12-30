# Evolução integral 2026-12

Início: 2026-12-30. Baseline: `main` em `c8e3679e69efd58578fae079d5793310e284088c` (v1.1.0).
Branch de trabalho: `evolution/2026-12-integral`. Este arquivo é o ponto de retomada.

Prescripta continua sendo uma demonstração sintética e educacional. Um teste técnico aprovado não é
validação clínica.

## Baseline executada em 2026-12-30

| Verificação | Resultado |
|---|---|
| Backend SQLite, suíte completa | 368 passed, 5 skipped |
| Backend PostgreSQL 17, suíte completa | 370 passed, 3 skipped |
| Security agendado `52314653134` | falha: `dnspython` 2.9.1, CVE-2026-128089 |
| Container agendado `52319452214` | falha: backend 7 HIGH; frontend 29 HIGH/CRITICAL |

## Achados

Estados: `REPRODUCED`, `VERIFIED` (corrigido, com teste que falhava antes), `OPEN`, `BLOCKED`.

| ID | Sev. | Estado | Resumo e evidência |
|---|---|---|---|
| RE-A02 | alta | VERIFIED | Seleção vazia aceitava tudo e o contexto lia a proposta inteira. `test_document_review_integrity.py`: 11 falhas antes. Sem as travas, os 2 testes de concorrência em PostgreSQL falham. |
| RE-A02b | alta | VERIFIED | Texto bruto pendente ou rejeitado chegava ao bundle por resumo e evento de timeline, e dali a IA e relatórios. |
| RE-A02c | média | VERIFIED | Nova extração rebaixava o documento e apagava do contexto fatos já aceitos. |
| RE-A03 | alta | VERIFIED | Contexto de paciente ia a provider externo em extração, explicação, relatório e protocolo. Agora o gateway exige classificação e nega antes da rede. `test_ai_data_egress_policy.py` captura o payload enviado. |
| RE-A03b | média | VERIFIED | Três providers de aconselhamento sem uso contornavam gateway e anti-SSRF. Removidos. |
| EVO-01 | média | OPEN | O extrator determinístico lê "alergia: dipirona" também como medicamento em uso e ignora negação. |
| EVO-02 | baixa | VERIFIED | Suíte PostgreSQL recriava o schema por teste. Com `TRUNCATE`, a parte mais lenta caiu de 366 s para 153 s na mesma máquina, com partes diferentes. |

## Decisões

- Aceite sem `accepted_entities` agora é erro 422. Antes significava aceitar tudo.
- Revisões antigas são reconstruídas só a partir do evento gravado. Sem evento, o documento sai do
  contexto até nova revisão.
- Provider externo continua disponível para conteúdo público e sintético (fontes, pesquisa agregada).
