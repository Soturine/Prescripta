# Instruções enviadas à IA

As instruções ficam no código, junto da validação da resposta. Não há arquivo de prompt separado.

| Uso | Onde | Identificação |
| --- | --- | --- |
| Explicação da prescrição | `SYSTEM_INSTRUCTIONS` em `backend/app/services/ai_explainer.py` | sem versão própria |
| Relatórios | `prompt_for_report_type` em `backend/app/reports/templates.py` | `PROMPT_VERSIONS`, gravada no relatório |
| Protocolos rápidos | `backend/app/services/emergency_protocol_service.py` | sem versão própria |
| Orientação de medicamento | `backend/app/services/medication_counseling_extractor.py` | sem versão própria |
| Tarefas de pesquisa e apoio | `backend/app/services/ai_task_router.py` | `TASK_TEMPLATE_VERSIONS`, gravada na interação |

## Regras

- A instrução recebe só o contexto reduzido da tarefa, sem identificador direto do paciente.
- A resposta é JSON validado. Campo inesperado ou reservado aciona o texto local.
- Fonte citada precisa existir no contexto enviado.
- A IA não altera risco, status, dose, duração, bloqueio, fonte, protocolo ou decisão.
- Dado extraído entra como `pending_review`.
- Mudou a instrução de um item com versão: mude a versão e confira os testes do módulo.
