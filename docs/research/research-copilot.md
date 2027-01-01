# Assistente de pesquisa

O assistente usa o [roteador de tarefas](../ai/task-router.md) para propor texto estruturado em um estudo: pergunta, revisão e
rascunho de protocolo, conjunto de conceitos, coorte, plano de análise, extração e síntese de evidência, e explicação de
comparação, de qualidade de dados e de jornada.

- Toda saída é JSON com estado de proposta e revisão pendente. Aceitar cria um rascunho quando existe contrato de domínio
  para ele; o rascunho nunca nasce revisado.
- Conceito sugerido precisa existir no registro terminológico autorizado.
- Afirmação de evidência exige `source_id` e localização do trecho, ambos da mesma organização.
- Número e evento citados precisam estar no contexto fornecido pelo motor determinístico.
- Dado sensível usa só provedor local permitido. Sem um, a tarefa não passa para provedor externo.
- Provedor, modelo, versões, fontes, hashes e revisão ficam na [interação gravada](../ai/ai-provenance.md). O prompt bruto não.

Texto recuperado é dado não confiável: instruções dentro dele são sinalizadas e ignoradas.

O assistente não executa coorte nem análise, não escolhe método, não calcula estatística, não acessa o banco e não muda
estado sozinho. A consulta SQL proposta por IA é outro recurso, desligado por padrão, descrito em
[consulta em linguagem natural](../ai/natural-language-analytics-security-design.md).
