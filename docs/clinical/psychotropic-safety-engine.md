# Psicotrópicos e saúde mental

`backend/app/services/psychotropic_safety.py` aponta combinações e fatores que pedem revisão. Os sinais são heurísticos e
deduplicados por código da regra, medicamentos normalizados e fator do paciente. Cada um informa severidade, motivo, pergunta
sugerida, fonte, status e ação humana.

## Vocabulário

A categoria `mental_health` cobre depressão, transtorno bipolar, mania e hipomania, risco suicida, ansiedade, epilepsia e
convulsões, ISRS, SNRI, tricíclicos, benzodiazepínicos, antipsicóticos, estabilizadores de humor, IMAO, sedação, limiar
convulsivo, síndrome serotoninérgica, virada maníaca, abstinência, álcool e substâncias. Exemplos de código: `uso_isrs`,
`uso_imao`, `epilepsia_convulsoes`, `risco_sedacao` e `risco_serotoninergico`.

## Regras demonstrativas

- ISRS/SNRI + IMAO exige revisão por risco grave.
- Serotoninérgicos combinados geram alerta de síndrome serotoninérgica.
- Antidepressivo com histórico de bipolaridade ou mania gera alerta de revisão profissional para risco de virada maníaca ou
  hipomania.
- Sedativos com álcool ou atividade de risco geram alerta de sedação e queda.
- Medicamentos que reduzem o limiar convulsivo com histórico de convulsão geram alerta.
- Lítio com fator renal, AINE ou diurético gera alerta de monitoramento.

A cobertura também inclui QT, valproato, lamotrigina, clozapina e metadona.

## Limites

O sistema não conclui diagnóstico nem trata um sinal como contraindicação automática. A ausência de sinal não comprova
segurança. A IA pode explicar o alerta gerado, mas não pode criar regra nova nem reduzir risco. As regras aguardam revisão de
especialista.
