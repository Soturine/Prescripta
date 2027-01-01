# Compatibilidade paciente–medicação

A checagem resume, em um nível e um score demonstrativo, como o perfil clínico do paciente se cruza com os metadados do
medicamento. Não é validação clínica nem probabilidade: organiza fatores para revisão profissional.

## Entradas

- alergias, comorbidades e reações adversas anteriores;
- medicamentos contínuos;
- condição renal, hepática, cardíaca e gastrointestinal;
- idade;
- cautelas, efeitos adversos e órgãos envolvidos no medicamento;
- alertas determinísticos já gerados.

## Cruzamentos

- histórico gastrointestinal com medicamento de cautela gastrointestinal;
- reação adversa anterior relacionada à classe ou ao efeito cadastrado;
- condição renal, hepática ou cardíaca com cautela do medicamento;
- idade avançada com cautela em idosos;
- comorbidades e contraindicações estruturadas.

## Níveis

- `baixa`: existe bloqueio crítico ou alerta crítico.
- `moderada`: existem alertas altos, múltiplos moderados ou perfil incompleto.
- `alta`: não há riscos relevantes e o perfil clínico está suficientemente completo.

A resposta inclui nível, score, fatores do paciente e do medicamento, razões, necessidade de revisão e aviso educacional. Um
nível alto não é liberação.
