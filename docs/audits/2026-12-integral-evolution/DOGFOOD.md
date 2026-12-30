# Uso real das ferramentas Soturine

Três formas de evidência aparecem aqui, e não são equivalentes:

- **ENGINE_EXECUTED**: a ferramenta rodou e mediu.
- **Conduzido por agente**: o agente aplicou um método do framework e julgou o resultado.
- **Importado**: resultado produzido fora da ferramenta. Não houve nesta rodada.

Comandos, versões, SHA e hashes estão no [manifesto](RUN_MANIFEST.json).

## Matriz

| Ferramenta | Versão | O que rodou | Estado |
| --- | --- | --- | --- |
| Assertiva | 1.10.0, `80fdc5d` | Backend: coleta, execução e cobertura nativas com pytest | ENGINE_EXECUTED em `bc70267`: 597 passaram, 10 pulados por exigirem PostgreSQL. Linhas 88,7%, branches 71,5% |
| Assertiva | idem | Interface: execução nativa com Vitest | ENGINE_EXECUTED |
| Assertiva | idem | Interface: Playwright | BLOCKED: a ferramenta não instrumenta testes de navegador. Rodaram direto, 44 passaram |
| Assertiva | idem | Mutação nativa do cálculo de dose | ENGINE_EXECUTED. Na primeira rodada, 13 de 39 detectados; na segunda, 38. O último foi fechado e conferido à mão |
| Derivanta Engine | 0.1.0, `809de3c` | `inspect --maintainability`, leitura estática | ENGINE_EXECUTED |
| Derivanta (framework) | `4858964` | Auditoria de testes, controles negativos e lista de release | Conduzido por agente |
| Assertiva e Engine com PostgreSQL | | A suíte PostgreSQL rodou direto, fora das ferramentas | NOT_RUN pela ferramenta |
| VozNativa, FTD, FTE e PBD | | Sem uso que ajudasse neste trabalho | NOT_APPLICABLE |

## O que as ferramentas mostraram no Prescripta

| Origem | Sinal | Julgamento |
| --- | --- | --- |
| Assertiva, execução | Um teste falhava em `aa842fb` | Verdadeiro. Corrigido |
| Assertiva, operações da API sem teste | 107 rotas listadas | 18 eram falso positivo da ferramenta, corrigido nela. O restante motivou `test_api_surface.py`, que chama todas as rotas |
| Assertiva, tempo esgotado | Primeira execução da candidata passou de 900 s em máquina ocupada | A ferramenta marcou BLOCKED, sem chamar de aprovado. Repetida com prazo maior |
| Assertiva, verificações fracas | Testes que só conferem o status do erro | Sinal estático. Os novos testes de recusa conferem também o banco |
| Assertiva, mutação | 26 defeitos no cálculo de dose passaram | Verdadeiro em parte. Os três arquivos de teste foram escolhidos por quem rodou e deixavam fora um teste que cobre a regra. O valor do limite por peso, porém, não era conferido por nenhum. Testes criados (EVO-25) |
| Engine, definições sem uso | 29 na primeira leitura, 15 agora | 14 removidas. As 15 são contratos de integração, um modelo de tabela e um esquema público |
| Engine, CI | 4 envios de arquivo que não falham | 3 corrigidos. O quarto guarda relatórios quando o próprio scan falha, e um passo seguinte exige os arquivos |
| Engine, CI | 2 scans com `continue-on-error` | Falso positivo de contexto: o passo "Require clean HIGH and CRITICAL scan reports" bloqueia depois |
| Engine, complexidade e cópias | 74 e 95 candidatos | Sinal, não defeito. Ficam em PRE-07 |
| Framework, controles negativos | Duas proteções quebradas sem que nada falhasse | Verdadeiro nos dois casos: EVO-21 e EVO-22 |

## Correção feita na ferramenta

[Assertiva #112](https://github.com/Soturine/Assertiva/pull/112), integrado em `8602073`: uma rota chamada
com chave entre aspas dentro do texto, como `f"/orders/{order['id']}/pay"`, era listada como nunca testada.
O teste mínimo falha antes e passa depois; a suíte da Assertiva passou (3195, 14 pulados). No Prescripta, a
lista caiu de 107 para 89 rotas. O exemplo enviado é genérico, sem nada deste projeto.

## Pendências de novembro nas ferramentas

Conferidas nas versões atuais.

| ID | Situação | Observação |
| --- | --- | --- |
| ENG-01 | Corrigido | Rotas e registros por decorador não são mais acusados |
| ENG-02, ENG-03 | Abertos | Uso só em teste e módulo que só reexporta não são distinguidos. Reproduzido em projeto mínimo |
| ENG-04 | Não conferido | O comando `evaluate` não foi usado nesta rodada |
| ENG-05, ENG-06 | Abertos | Função vazia em pasta de fixture e linguagem de pasta ignorada pelo Git ainda aparecem |
| AS-02, AS-07 | Corrigidos | Causa da falha de coleta no relatório; limpeza não derruba a auditoria |
| AS-08, AS-09 | Corrigidos | Dependências opcionais; erro de biblioteca não é mais atribuído ao produto |
| AS-03, AS-04 | Parciais | O backend roda da raiz e a interface pela própria pasta; Playwright segue bloqueado |
| AS-10 | Aberto | Variáveis que mudam o pytest não aparecem no relatório |
| AS-05, AS-06 | Não conferidos | Dependem de cenário que não ocorreu |
| DF-002 | Coberto em parte | O framework já pede para separar sobrevivente real de proteção redundante. O NC-03 mostrou por que: havia duas proteções, e só uma cobria alteração direta no banco |
| DF-003 | Aberto | Sem orientação sobre porta ocupada em teste local |

Os itens abertos não atrapalharam este trabalho. Não foram alterados para não virar melhoria sem uso real.
