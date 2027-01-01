# Roteador de tarefas de IA

`AITaskRouter` recebe uma tarefa tipada, confere provedor e classificação dos dados, reduz o contexto, chama o provedor ou o
texto local e valida a saída antes de gravar uma [`AIInteraction`](ai-provenance.md).

## Tarefas

- explicação de decisão clínica e resumo de jornada do paciente;
- estruturação de pergunta, revisão e rascunho de protocolo de pesquisa;
- sugestão de conjunto de conceitos, rascunho de coorte e de plano de análise;
- extração, resumo e síntese de evidência;
- explicação de resultados, de comparações e de qualidade de dados;
- lista de verificação de métodos causais.

Cada tarefa tem modelo de instrução versionado em `TASK_TEMPLATE_VERSIONS`
(`backend/app/services/ai_task_router.py`).

## Limites

- Dado `sensitive` ou `restricted` só vai para `ollama`. Sem provedor local, a tarefa não passa para um externo. A
  preferência do usuário não muda essa regra.
- Estudo, paciente e fontes são conferidos dentro da organização.
- Rascunho de coorte passa pelo mesmo validador determinístico da definição de coorte.
- Afirmação sobre evidência só cita `source_id` enviado no pedido.
- Saída inválida é rejeitada, nunca corrigida em silêncio.
- A IA não executa coorte, não conta pacientes e não escreve em tabela clínica ou de pesquisa.

Toda saída começa em `needs_review`. Aceitar ou rejeitar é outra operação, humana e auditada, sem efeito automático em
decisão, protocolo, coorte ou dado do paciente.
