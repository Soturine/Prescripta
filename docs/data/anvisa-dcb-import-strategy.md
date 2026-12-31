# Lista DCB e consulta à Anvisa

A Denominação Comum Brasileira (DCB) é o nome oficial de cada substância no Brasil. O Prescripta a usa
para reconhecer que dois nomes tratam da mesma substância.

## Importar a lista oficial

A Anvisa publica a lista em planilha, na página da
[DCB](https://www.gov.br/anvisa/pt-br/assuntos/farmacopeia/dcb). A atualização mais recente encontrada em
30/12/2026 é a da [Instrução Normativa 462/2026](https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2026/anvisa-publica-lista-atualizada-das-denominacoes-comuns-brasileiras-1).
O download é manual: o projeto não automatiza o acesso ao site. Salve a planilha como CSV antes de importar.

```bash
cd backend
python -m app.cli.dcb import --help
python -m app.cli.dcb status
```

O comando mostra o que entra, sai e muda de nome antes de qualquer efeito, guarda o SHA-256 do arquivo e
só passa a usar a lista depois da ativação. A versão anterior pode ser reativada.

## Consulta assistida

1. A pessoa digita o princípio ativo ou o nome comercial.
2. O sistema procura no catálogo local.
3. Sem resultado, oferece o endereço da consulta oficial.
4. O que for cadastrado a partir dela entra como `pending_review` e espera revisão humana.

`GET /api/medication-sources/anvisa/search?q=dipirona` devolve `local_match` ou `assisted_lookup`.

## Limites

- Sem raspagem de páginas e sem API que a Anvisa não oferece.
- openFDA e DailyMed não são fonte primária para o Brasil.
- O importador foi testado com listas sintéticas no mesmo formato, não com o arquivo oficial.
- A DCB não informa dose, interação nem contraindicação.
