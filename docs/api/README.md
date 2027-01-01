# Contrato da API

`openapi.json` é o contrato atual, gerado pela aplicação. A CI falha se ele não corresponder ao código.

A versão do produto aparece ali como `0.0.0+contract`, para que subir a versão não gere um arquivo novo sem mudança na
API. O contrato com o número real vai anexado à release do GitHub, com SHA-256 e atestação de origem.

A rota de checagem de prescrição recebe a posologia no objeto `dose` (quantidade, unidade, frequência, via e duração). Os
campos estão em `MedicationDoseInputSchema`, no contrato, e em `backend/app/schemas/prescription_schema.py`.

## Listas

Lista que cresce vem em páginas (`page` e `page_size`, ou `limit` e `offset`), com o total no cabeçalho `X-Total-Count`.
Em `GET /patients` e `GET /medications`, `q` procura sem diferenciar acento ou maiúscula.

`PatientRead.revision` muda a cada gravação. Devolva-a em `expected_revision` ao editar: se a ficha mudou, a resposta é 409
e nada é gravado.

## Compatibilidade

`openapi-policy.json` aponta a tag de comparação e o hash do contrato dela. Rota, operação, schema, campo opcional ou
resposta nova passam. Qualquer outra diferença reprova: tipo, valor aceito, campo obrigatório, parâmetro, código de
resposta, autenticação ou limite. Uma mudança intencional entra em `reviewed_changes` com o motivo; item sem motivo ou
que não existe mais também reprova.

```powershell
python scripts/openapi_contract.py write      # depois de mudar uma rota ou schema
python scripts/openapi_contract.py compat     # compara com a tag de referência
python scripts/openapi_contract.py release openapi-v2.0.0.json
```

Publicada uma release, atualize `baseline_tag`, `baseline_path` e `baseline_sha256`, e esvazie `reviewed_changes`.
