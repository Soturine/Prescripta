# Resumo de orientações do medicamento

`MedicationCounselingSummary` é o resumo prático de segurança de um medicamento. Ele não decide risco e não altera o resultado
da prescrição: status, `risk_level`, bloqueio, dose crítica e recomendação vêm das regras determinísticas.

## Campos principais

- medicamento ou princípio ativo;
- `source_id`, fonte, URL, jurisdição e versão;
- `validation_status`: `pending_review`, `curated`, `validated`, `rejected` ou `obsolete`;
- `generated_by`: `ai_provider`, `fallback_deterministic`, `manual_curated` ou `seed_demo`;
- efeitos principais, avisos de atividades, sinais de alerta e monitoramento;
- resumo para paciente, resumo profissional e evidência extraída.

## Regras

- Resumo gerado fica em `pending_review` e nunca aparece como validado.
- Resumo `curated` ou `validated` tem prioridade.
- Fonte alterada exige nova revisão.
- Cada perfil gera, revisa ou lê conforme as suas capacidades.

A checagem inclui o resumo em `patient_counseling`, ao lado de `missing_data_mode` e `contextual_question`. Como o texto é
extraído está em [counseling extractor](../ai/counseling-extractor.md).
