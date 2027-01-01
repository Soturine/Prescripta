# Identificadores do paciente

`PatientIdentifier` guarda o tipo, um resumo do valor feito com `PRESCRIPTA_SECRET_KEY`, o sistema emissor, a máscara de
exibição e a marca de identificador principal. O número completo não é persistido.

Os tipos aceitos ficam em `backend/app/domain/country.py`, como `internal_record_number`, `hospital_record_number`,
`insurance_member_number`, `CNS`, `CPF` e `external_system_id`. O dígito é conferido quando uma pessoa digita o documento. O
que vem de outro sistema entra como veio, depois da revisão.

Nome e data de nascimento não bastam para juntar cadastros, e o sistema nunca junta pacientes sozinho. Na importação, uma
pessoa escolhe o paciente e decide item por item na [reconciliação](../interoperability/clinical-reconciliation.md).
