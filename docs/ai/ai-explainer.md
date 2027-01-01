# IA explicativa

A IA explicativa transforma alertas já calculados pelo backend em texto claro para revisão profissional. Ela não decide risco,
não libera prescrição e não calcula dose.

`POST /api/prescriptions/explain` usa o provedor configurado em [Configuração de IA](provider-configuration.md). O contexto é
classificado como sensível, então só um provedor local o recebe; nos demais casos a resposta é o texto local.

## Entrada

O resultado já calculado: paciente e medicamento, dose, via e duração, status e risco, alertas, compatibilidade, trechos da
base educacional, alternativas avaliadas pelo motor de risco e orientações ao paciente, quando existirem.

## Saída

- explicação simples e resumo técnico;
- perguntas de revisão;
- status, risco e códigos críticos originais;
- fontes citadas;
- seção "Como explicar ao paciente", quando houver orientação.

## Onde a IA aparece

| Módulo | O que faz |
| --- | --- |
| Checagem | explica alertas, dados faltantes e perguntas de contexto |
| Relatórios | compõe a narrativa a partir das evidências do relatório |
| Protocolos rápidos | explica a estrutura e as limitações do protocolo |
| Medicamentos | estrutura a fonte fornecida em [orientação pendente de revisão](counseling-extractor.md) |
| Pesquisa | propõe rascunhos pelo [roteador de tarefas](task-router.md) |

## Regras comuns

- A resposta é JSON validado. Falha de fonte, formato ou provedor aciona o texto local.
- A IA não altera dose, status, risco, bloqueio, protocolo ou regra, e não cita fonte ausente do contexto.
- Fonte internacional é apoio secundário no contexto brasileiro.
- A chave nunca aparece em resposta, log ou auditoria.
