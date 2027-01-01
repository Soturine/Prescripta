# Taxonomia de efeitos adversos

Lista controlada que organiza os resumos práticos, em `backend/app/services/adverse_effect_taxonomy.py`.

- `sleep_attention`: insônia, sonolência, sedação, atenção e reflexos, tontura, confusão e fadiga.
- `daily_activity`: dirigir, operar máquinas, trabalho em altura, atividade de risco, queda, cuidador e alta atenção.
- `mood_behavior`: humor, ansiedade, irritabilidade, piora psiquiátrica, agitação, apatia e risco serotoninérgico.
- `appetite_weight`: apetite, peso e glicemia.
- `sexual_reproductive`: libido, função sexual, ejaculação, ciclo, contracepção, gestação e lactação e fertilidade.
- `neurologic`: dor de cabeça, tremor, convulsão, parestesia e vertigem.
- `temperature_autonomic`: hipotermia, hipertermia, sudorese e calafrios.
- `cardiovascular_pressure`: hipotensão, hipotensão ortostática, palpitação, arritmia e síncope ou desmaio.
- `gastrointestinal`: náusea, vômito, diarreia, constipação, dor abdominal e sangramento GI.
- `renal_hepatic`: cautela, toxicidade e monitoramento renal e hepático.
- `red_flags`: procurar atendimento, alergia, falta de ar, inchaço, desmaio, sangramento e dor intensa.

O backend normaliza aliases para os códigos da lista e descarta categoria fora do contrato. A lista é demonstrativa.
