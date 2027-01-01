# Perfil funcional do paciente

`PatientFunctionalProfile` registra o contexto de vida que muda a orientação prática: dirigir, dirigir por profissão, operar
máquinas, trabalhar em altura, risco de queda, turno noturno, cuidar de alguém, atividade de alta atenção, álcool frequente,
histórico de quedas e baixa tolerância a sedação ou tontura.

- O perfil não é obrigatório para prescrever, e a falta dele gera aviso, não bloqueio.
- Medicamento com tontura, sedação, hipotensão ou efeito sobre reflexos gera pergunta quando as atividades são desconhecidas e
  orientação própria quando são conhecidas.
- Cada campo aceita **Sim**, **Não** e **Não informado**. Mudanças são auditadas.
