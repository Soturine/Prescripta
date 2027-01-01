# Mapeamento FHIR na importação

O importador reconhece um subconjunto educacional de FHIR Bundle JSON.

## Recursos reconhecidos

- `Patient`
- `AllergyIntolerance`
- `Condition`
- `MedicationStatement`
- `MedicationRequest`
- `Observation`
- `DiagnosticReport`
- `DocumentReference`

## Saída interna

Cada recurso vira `ClinicalSourceRecord` com:

- `source_payload`: recurso original.
- `mapped_payload`: valor normalizado demonstrativo.
- `confidence`: confiança aproximada.
- `record_type`: tipo interno.

O mapeamento não é FHIR completo e não substitui validação institucional. FHIR não tem campo único para os dados
ocupacionais do perfil funcional, então eles são preenchidos no próprio Prescripta.

## O que a origem afirma

O texto do registro não basta. O importador também lê `status`, `clinicalStatus` e `verificationStatus`:

| Na origem | No Prescripta |
| --- | --- |
| Ativo ou confirmado | Item para revisão, como dado atual |
| `refuted`, `entered-in-error`, `inactive`, `resolved`, `remission`, `stopped`, `completed`, `not-taken`, `cancelled` | Aparece como descartado ou encerrado. Aceitar não muda o cadastro |
| "Sem alergias conhecidas" e equivalentes | Ausência confirmada, só depois do aceite daquele item. Recusada (409) se o cadastro já tem algo |
| "Não informado" | Continua desconhecido |

Nenhum desses casos entra pelo aceite em lote.

Em R4, `AllergyIntolerance` não tem o campo `status`. O importador exige `clinicalStatus` ou
`verificationStatus`.
