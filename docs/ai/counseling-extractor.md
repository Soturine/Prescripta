# Extrator de orientações

`MedicationCounselingExtractor` transforma trechos recuperados em orientação estruturada sobre um medicamento.

1. Resolve o medicamento e o princípio ativo.
2. Recupera texto da base educacional, da fonte cadastrada ou do trecho informado.
3. Envia ao provedor só esse texto, sem dado de paciente.
4. Valida o JSON e normaliza as categorias pela [taxonomia controlada](../clinical-rules/adverse-effect-taxonomy.md).
5. Salva como `pending_review`. Passar a `curated` ou `validated` exige revisão humana.

`ConfiguredAIProvider` usa o provedor da [configuração de IA](provider-configuration.md).
`FallbackDeterministicProvider` extrai termos só dos trechos recebidos, sem chamada externa.

A instrução manda ler apenas os trechos fornecidos, não inventar efeito, marcar evidência insuficiente e citar a fonte.
JSON inválido é rejeitado, categoria desconhecida é descartada e `confidence` vale `insufficient_evidence` quando o texto não
sustenta o resumo. O extrator não muda status, severidade nem bloqueio de prescrição.
