# Lista DCB e consulta à Anvisa

A Denominação Comum Brasileira (DCB) é o nome oficial de cada substância no Brasil. O Prescripta a usa
para reconhecer que dois nomes tratam da mesma substância.

## Importar a lista oficial

A Anvisa publica a lista em planilha do Excel. O download é manual, porque o projeto não automatiza o
acesso ao site:

1. Abra a coleção [Denominações Comuns Brasileiras](http://bibliotecadigital.anvisa.gov.br/jspui/handle/anvisa/11933)
   da Biblioteca Digital da Anvisa.
2. Entre no item marcado como **VIGENTE** e baixe a planilha. Em 31/12/2026 era a da Instrução Normativa
   473, de 2 de outubro de 2026.
3. Abra o Prescripta ao menos uma vez, para que o banco exista.
4. Importe o arquivo como veio, sem abrir e salvar de novo.

```bash
cd backend
python -m app.cli.dcb import "lista.xlsx" --version "IN 473/2026" --reference "endereço da página" --dry-run
python -m app.cli.dcb import "lista.xlsx" --version "IN 473/2026" --reference "endereço da página"
python -m app.cli.dcb activate <código mostrado na importação>
python -m app.cli.dcb status
```

O comando mostra o que entra, sai e muda de nome antes de qualquer efeito, guarda o SHA-256 do arquivo e
só passa a usar a lista depois da ativação. A versão anterior pode ser reativada.

### O que o importador conserta

A planilha oficial traz defeitos no número CAS. O importador só aceita um conserto que o dígito verificador
confirme, e mostra quantos fez:

| Defeito | O que acontece |
| --- | --- |
| CAS que o Excel transformou em data | Volta ao número original |
| Ponto no fim ou hífen especial | Corrigido |
| CAS que continua inválido | Fica em branco e aparece no resultado; nada é adivinhado |
| Linha só com histórico de alteração | Ignorada, porque não é outra substância |

Na lista da IN 473/2026 são 12.760 substâncias, 197 CAS recuperados e 26 em branco. O CAS é informativo: o
reconhecimento usa o nome. Número repetido, nome ausente, lista dividida em abas ou CAS inválido em mais de
1% das linhas fazem o arquivo inteiro ser recusado.

Também é aceito um CSV com as colunas número, nome e CAS. Nele nada é consertado: um erro recusa o arquivo.

## Consulta assistida

1. A pessoa digita o princípio ativo ou o nome comercial.
2. O sistema procura no catálogo local.
3. Sem resultado, oferece o endereço da consulta oficial.
4. O que for cadastrado a partir dela entra como `pending_review` e espera revisão humana.

`GET /api/medication-sources/anvisa/search?q=dipirona` devolve `local_match` ou `assisted_lookup`.

## Limites

- Sem raspagem de páginas e sem API que a Anvisa não oferece.
- openFDA e DailyMed não são fonte primária para o Brasil.
- A lista oficial não é distribuída com o projeto. Os testes usam linhas fictícias com os mesmos defeitos; o
  arquivo da IN 473/2026 foi importado à parte, e uma edição futura pode mudar de formato.
- Estar na lista não dá regra ao catálogo: a substância sem regra continua gerando dados insuficientes.
- A DCB não informa dose, interação nem contraindicação.
