# Modo sem histórico

Quando faltam dados do paciente, a checagem diz o que falta e o que isso limita. A tela mostra o quadro **Dados faltantes**
com alergias, medicamentos contínuos, condição renal e hepática, gestação ou lactação, perfil funcional e atividades que exigem
atenção.

- Falta de histórico não bloqueia sozinha: o backend devolve `does_not_block_flow = true`.
- Dado ausente também não vira resposta negativa. O resultado não sai como favorável.
