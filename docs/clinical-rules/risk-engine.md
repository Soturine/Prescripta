# Motor de risco

`backend/app/services/risk_engine.py` aplica as regras e devolve os alertas e o resumo de dose. Status, risco agregado e
recomendação são do `ClinicalDecisionOrchestrator`, que reúne também dose, psicotrópicos, política do prescritor e cobertura.

## Entradas

- Paciente: idade, alergias, comorbidades, condições, medicamentos contínuos, reações anteriores, perfil funcional e fatores
  neuropsiquiátricos e reprodutivos.
- Medicamento: princípio ativo, aliases, limites, vias, cautelas, mecanismo, metabolismo, eliminação, CYP, fonte, jurisdição
  e status de validação.
- Dose, com unidade, frequência, via e duração, no formato descrito no [motor de dose](../clinical/dose-intelligence.md).
- Indicação ou quadro demonstrativo e observações do profissional.

Identificadores do paciente servem só para reconhecer a pessoa, nunca para decisão clínica.

## Regras

- Alergia ao medicamento, princípio ativo ou classe: alerta crítico e bloqueio.
- Dose diária acima da dose máxima: alerta crítico e bloqueio.
- Duração planejada acima do limite demonstrativo: alerta alto.
- Dose acumulada estimada acima do limite acumulado: alerta alto.
- Limite por condição clínica: alerta quando o paciente possui condição com limite específico.
- Interação medicamentosa demonstrativa: alerta alto ou crítico.
- Cinco ou mais medicamentos contínuos: alerta moderado.
- Idade maior ou igual a 65 anos: aumenta o risco agregado em um nível, com teto `alto`. A
  elevação por idade, isolada, não gera bloqueio; `critico`/`bloqueado` exige achado crítico
  próprio. `compose_risk_level` é a única função que compõe o risco, usada pelo orquestrador na
  checagem, no CDS e nas alternativas, e é monotônica: acrescentar um achado nunca reduz o nível.
  O teto é decisão de engenharia pendente de revisão clínica (ADR 010).
- Cautela em idosos: alerta quando o medicamento possui esse marcador.
- Condição renal, hepática, cardíaca ou gastrointestinal relacionada à cautela do medicamento: alerta alto ou moderado.
- Reação adversa prévia relacionada ao medicamento, classe ou efeito: alerta alto.
- Comorbidade contraindicada: alerta alto.
- Via não permitida: alerta alto.
- Rifampicina ou rifabutina com contraceptivo hormonal: alerta de possível redução de eficácia. O motor não afirma que todo
  antibiótico corta anticoncepcional.
- Perfil clínico incompleto: aviso de revisão quando há contexto clínico parcial.

Uso contínuo, monitoramento e uso prolongado estão em
[dose acumulada e duração](cumulative-dose-and-duration.md).

## Saídas

- `prescription_status`: `liberado`, `atencao` ou `bloqueado`.
- `risk_level`: baixo, moderado, alto ou crítico.
- Alertas com severidade, código, mensagem e recomendação.
- Resumo de dose diária, duração e dose acumulada.
- [Compatibilidade](patient-medication-compatibility.md) e fatores considerados.
- [Clinical Context Graph](../architecture/clinical-context-graph.md) lógico.

A resposta também traz `patient_counseling`, `missing_data_mode` e `contextual_question`. Eles orientam a conversa com o
paciente e não alteram status, risco, severidade, dose nem recomendação.

## Revisão humana

Exigida quando o status não é `liberado`, quando a compatibilidade é baixa ou moderada ou quando faltam dados relevantes do
perfil clínico.

## Documentos relacionados

- Paciente: [vocabulário clínico](controlled-clinical-vocabulary.md),
  [fatores reprodutivos](reproductive-gynecologic-risk-profile.md),
  [psicotrópicos e saúde mental](../clinical/psychotropic-safety-engine.md),
  [perfil funcional](../product/patient-functional-profile.md),
  [modo sem histórico](../product/no-history-mode.md) e [identificadores](patient-identifiers-and-matching.md)
- Medicamento: [princípio ativo](active-ingredient-first-model.md), [fontes brasileiras](brazilian-medication-sources.md),
  [farmacocinética](pharmacokinetics-and-mechanism-profile.md), [efeitos adversos](adverse-effect-taxonomy.md),
  [resumo de orientações](medication-counseling-summary.md) e [dados de demonstração](medication-seed-notes.md)
- Prescrição: [política do prescritor](../clinical/prescriber-policy-engine.md),
  [substâncias controladas](../clinical/controlled-substances-br-policy.md) e
  [anestesia](../clinical/anesthesia-dose-rules.md)

As regras são demonstrativas e não são clinicamente completas.
