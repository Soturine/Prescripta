# Reconciliação clínica

Depois de uma importação FHIR, JSON ou CSV, `ClinicalReconciliationService` compara cada registro com o cadastro local. O
lote fica em `pending_review`, e nenhum dado clínico muda antes de uma pessoa decidir.

## O que é comparado

Dados demográficos, identificadores externos, alergias, condições, medicamentos em uso, observações, documentos e perfil
funcional. Cada item mostra campo, valor atual, valor importado, fonte, confiança e um selo: `novo`, `duplicado`,
`conflito`, `possivel_match`, `aceito`, `rejeitado`, `revisao_necessaria`, `fonte_externa` ou `fonte_pendente`.

Medicamentos são comparados pelo princípio ativo. Marcas como Novalgina e Anador resolvem para dipirona quando estão no
vocabulário curado.

## Decidir

- Cada item é aceito ou rejeitado, com justificativa opcional. Aceitar aplica só o campo correspondente.
- O aceite em lote alcança só itens sem conflito, duplicidade ou revisão necessária.
- Identificador aceito é guardado como hash e máscara, sem o valor bruto.
- Nada é aceito em lote sem paciente. Ligar o paciente é feito uma vez e não se desfaz: um lote errado é rejeitado.
- A decisão é final. Item aceito não volta a rejeitado, e lote encerrado não reabre. Repetir a mesma resposta não muda nada.
- O lote só termina quando todos os itens têm decisão.
- A auditoria registra quem decidiu, quando, qual item, a fonte e a justificativa. Os valores ficam no lote, não na trilha.

## Rotas

- `POST /api/integrations/imports/{id}/patient`
- `GET /api/integrations/imports/{id}/reconciliation`
- `POST /api/integrations/imports/{id}/reconciliation/items/{item_id}/accept`
- `POST /api/integrations/imports/{id}/reconciliation/items/{item_id}/reject`
- `POST /api/integrations/imports/{id}/reconciliation/accept-safe`

## Limites

Um arquivo JSON ou CSV tem até 1 MB e 2.000 itens. Um arquivo FHIR trata de uma pessoa só. Fora disso, ou fora do formato,
a resposta é 422 com o motivo e a linha.

A reconciliação é demonstrativa. Não cobre todos os recursos FHIR, o histórico ao longo do tempo nem a qualidade de dados de
sistemas reais.
