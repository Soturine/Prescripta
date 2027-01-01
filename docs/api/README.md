# Contrato da API

`openapi.json` é o contrato atual, gerado pela aplicação. A CI falha se ele não corresponder ao código.

A versão do produto aparece ali como `0.0.0+contract`: subir a versão não muda a API, então não gera mais
39 mil linhas repetidas por release. O arquivo completo de cada versão, com o número real, vai anexado à
release do GitHub, com SHA-256 e atestação de origem.

## Compatibilidade

`openapi-policy.json` aponta a tag da última release e o hash do contrato dela. A comparação lê o arquivo
direto da tag. Rota, operação, schema, campo opcional ou resposta nova passam. Qualquer outra diferença
reprova: tipo, valor aceito, campo obrigatório, parâmetro, código de resposta, autenticação ou limite. Uma
mudança intencional entra em `reviewed_changes` com o motivo; item sem motivo ou que não existe mais também
reprova.

```powershell
python scripts/openapi_contract.py write      # depois de mudar uma rota ou schema
python scripts/openapi_contract.py compat     # compara com a última release
python scripts/openapi_contract.py release openapi-v1.9.0.json
```

Depois de publicar uma release, a próxima versão troca `baseline_tag`, `baseline_path` e
`baseline_sha256`, e esvazia `reviewed_changes`.

## Versões anteriores

Até a 1.2.1 havia uma cópia por versão nesta pasta. Elas continuam nas tags, no endereço abaixo.

| Versão | SHA-256 |
| --- | --- |
| [0.9.3](https://github.com/Soturine/Prescripta/blob/v0.10.0/docs/api/openapi-v0.9.3.json) | `884f09a2d3833a71161d7621bf4ecc0d909b895c993d96aa52ee699e80b0358a` |
| [0.10.0](https://github.com/Soturine/Prescripta/blob/v0.10.0/docs/api/openapi-v0.10.0.json) | `a4496a00c149e626e4e7f57fe9eae0b1e1d1ea61edac912164ebe58b8bdae395` |
| [1.0.0](https://github.com/Soturine/Prescripta/blob/v1.0.0/docs/api/openapi-v1.0.0.json) | `92b732c44cc251fb344f2c3fb640373e50975395ca67102632f19ed650be4052` |
| [1.1.0](https://github.com/Soturine/Prescripta/blob/v1.1.0/docs/api/openapi-v1.1.0.json) | `641e12565da7375c8bbfa44d59b5470e7bdc4bd14d07cb41195bcfa56d7ffe8d` |
| [1.2.0](https://github.com/Soturine/Prescripta/blob/v1.2.0/docs/api/openapi-v1.2.0.json) | `86083fe24bf6413a850f53fe61cc61d112e68538b881308314b5888569b3f542` |
| [1.2.1](https://github.com/Soturine/Prescripta/blob/v1.2.1/docs/api/openapi-v1.2.1.json) | `04dd50f74fd30eb7635430f8c881a9d1813ca75b0e787b5c1501e993d649c64c` |

Para recuperar uma delas: `git show v1.1.0:docs/api/openapi-v1.1.0.json`.
