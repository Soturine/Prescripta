# Fontes de medicamentos

Para contexto brasileiro, o Prescripta prioriza Anvisa, Bulário e DCB.

## Referências oficiais

- Bulário Eletrônico da Anvisa: <https://www.gov.br/anvisa/pt-br/sistemas/bulario-eletronico>
- Página de DCB da Anvisa: <https://www.gov.br/anvisa/pt-br/assuntos/farmacopeia/dcb>
- Bulas, rótulos e nome comercial: <https://www.gov.br/anvisa/pt-br/assuntos/medicamentos/bulas-e-rotulos>

O Bulário dá acesso às bulas para a população e para profissionais. A DCB é a nomenclatura oficial de princípios ativos no
Brasil. Como importar a lista está em [lista DCB](../data/anvisa-dcb-import-strategy.md).

## Ordem para contexto BR

1. Anvisa, Bulário e DCB.
2. Curadoria manual com referência brasileira.
3. Fonte global.
4. Fonte internacional, com aviso de jurisdição.

Se uma fonte brasileira e uma internacional discordam, vale a brasileira. openFDA, DailyMed, FDA e RxNorm não são fonte
primária para decisões no Brasil.

## Regras

- O sistema não promete cobertura de todos os medicamentos.
- Não há raspagem de páginas nem uso de API que a Anvisa não documente.
- Dado demonstrativo mantém `validation_status` igual a `demo` ou `pending_review`.
- A IA pode explicar o conflito e a jurisdição. Não pode mudar risco, status, bloqueio, dose ou recomendação.

## Exemplo: dipirona

Dipirona (metamizol) é comum no Brasil e tem tratamento regulatório diferente em outros países. O Prescripta mostra a
diferença e não transforma a divergência internacional em bloqueio.
