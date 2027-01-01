# Uso das ferramentas do ecossistema

**Nativo** quer dizer que a própria ferramenta rodou e gerou o resultado. **Conduzido** quer dizer que um agente aplicou
o método dela.

## v2.0.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (com a correção do #118) | Auditoria estática das mudanças desde a v1.9.0 | `NATIVE_EXECUTED` | Um sinal verdadeiro: a recusa de data inválida só conferia o código HTTP. Agora confere o campo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | De 260 sinais na v1.9.0 para 212. As dez definições "sem uso" são rotas e tratadores registrados por decorador |
| Derivanta (framework) | `4858964` | Controles negativos, medição de desempenho e uma revisão independente | `AGENT_LED_METHOD` | 17 proteções novas, todas vigiadas ao final; CON-13 e CON-14 vieram da medição, e CON-15 a CON-22, da revisão |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

Nenhum defeito novo nas ferramentas.

### Controles negativos

Uma das 17 proteções foi quebrada sem que nenhum teste reclamasse: NC-361, mostrar uma exceção clínica para revisar a quem não tem o
perfil pedido. O teste aceitava também a recusa por falta de permissão, e era isso que acontecia. Agora a pessoa do teste tem a
permissão e o perfil errado.

### O que a retirada do legado mostrou

Apagar um formato antigo só é seguro quando um teste usa o caminho padrão. O rascunho de coorte sem IA ainda gerava o formato
retirado (CON-11), e os testes sempre mandavam a definição pronta, o que a tela nunca faz.

### O que a revisão independente mostrou

O teste da recusa de banco antigo só usava um banco com coluna a menos. Um banco antigo de verdade também tem colunas a mais, e esse
era aceito (CON-15). E a corrida entre dois revisores passou a aparecer só quando o teste esperou os dois pedidos lerem a mesma
solicitação: na primeira versão, um terminava antes de o outro conectar, e o teste aprovava o defeito.

## v1.9.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (com a correção do #118) | Auditoria estática das mudanças desde a v1.8.0 | `NATIVE_EXECUTED` | Um sinal verdadeiro: dois testes de recusa só conferiam o código HTTP. Agora conferem também que nada foi gravado |
| Cosmic Ray | 8.10.0 | 148 trocas nas regras de entrega dos avisos | `DIRECT_TOOL_FALLBACK` | 110 percebidas. As outras 38 mudam só quanto se espera entre tentativas, que é uma escolha |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 260 sinais, três em arquivos desta onda e nenhum defeito. A tabela repetida de ambientes locais fica para a v2.0.0 |
| Derivanta (framework) | `4858964` | Controles negativos e uma revisão independente | `AGENT_LED_METHOD` | 69 proteções, todas vigiadas ao final; quase todos os problemas EXT vieram da revisão |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

Nenhum defeito novo nas ferramentas.

### Controles negativos

Das 55 proteções do servidor, sete foram quebradas sem que nenhum teste reclamasse, e uma troca não chegou a ser aplicada.
Cada uma ganhou teste ou teve a troca refeita, e as oito foram repetidas. As 14 da interface foram percebidas na primeira vez.

| Controle | O que não era vigiado |
| --- | --- |
| NC-299 | Ver na lista os avisos de outra clínica |
| NC-303 | Pôr na fila um aviso que ninguém pediu |
| NC-308 | Avisar depois que a pessoa perdeu a permissão |
| NC-309 | Avisar com o módulo desligado |
| NC-312 | Usar no aviso o acesso de emergência da pessoa |
| NC-323 | Aceitar endereço com acento, que nunca chega |
| NC-339 | Aceitar uma chave que se passa por conexão. O teste existia, mas o pedido era recusado por outro motivo |

### O que só a CI mostrou

Um teste de navegador abria o primeiro registro da tela, e ela tem duas listas que carregam em separado. Quando a de assinados
chegava antes, ele abria o registro de outro teste. A falha foi repetida atrasando a lista de rascunhos, e o teste passou a
procurar só nela.

## v1.8.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (com a correção do #118) | Auditoria estática das mudanças desde a v1.7.0 | `NATIVE_EXECUTED` | Um sinal verdadeiro: testes de conexão que só conferiam o código HTTP. Agora conferem o motivo e o que ficou gravado |
| Cosmic Ray | 8.10.0 | 717 trocas na leitura do pedido de outro sistema e nas regras de país | `DIRECT_TOOL_FALLBACK` | Resultado abaixo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 259 sinais. Um útil: a volta do outro prontuário fazia coisas demais em uma função, e foi dividida |
| Derivanta (framework) | `4858964` | Controles negativos e uma revisão independente | `AGENT_LED_METHOD` | 69 proteções novas, todas vigiadas ao final; a revisão achou 14 problemas |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

Nenhum defeito novo nas ferramentas.

### Mutação

| Arquivo | Trocas | Percebidas |
| --- | ---: | ---: |
| `cds_hooks.py`, que lê o pedido de prescrição de outro sistema | 489 | 437 |
| `country.py`, com os documentos de cada país | 228 | 209 |

Das 71 que passaram, 33 estão em anotação de tipo e 38 não mudam o resultado.

Pela API, cada troca levava cerca de um minuto. Um arquivo de testes que chama a regra direto baixou isso para cerca de um
segundo e ficou no projeto: `test_hook_reader.py`. A primeira passada mostrou beiradas sem teste: dose por dia, peso abaixo
de 1 kg, idade de 130 anos, lista com exatamente 200 itens e dois pedidos iguais no mesmo envio. O código já estava certo.

Uma das rodadas marcou tudo como percebido porque o arquivo de teste nem abria. O resultado foi descartado e a rodada,
repetida com a base verde.

### Controles negativos

Oito das 69 proteções foram quebradas sem que nenhum teste reclamasse. Sete ganharam teste. A oitava (NC-247) era uma troca
que não chegava a mostrar o comentário; o teste passou a conferir o valor exato.

| Controle | O que não era vigiado |
| --- | --- |
| NC-221 | Aprovar a conexão de outra organização |
| NC-238 | Tratar a primeira página como lista inteira |
| NC-244 | Aceitar peso ainda não confirmado |
| NC-263 | Levar o segundo fator ligado e sem o segredo, o que tranca a pessoa fora |
| NC-265 | Levar o documento original junto |
| NC-266 | Deixar uma conexão atravessar a mudança |
| NC-269 | Dar tarefas de recepção a quem não atende |

### O que só o navegador mostrou

O axe reprovou a tela de importações (INT-24) porque outro teste tinha deixado um lote esperando. Sozinho, ele nunca abria
a tela com dados.

## v1.7.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (com a correção do #118) | Auditoria estática das mudanças desde a v1.6.0 | `NATIVE_EXECUTED` | Um sinal verdadeiro nesta onda: o teste da gravação que falha só conferia o código HTTP. Agora confere que nada foi gravado |
| Cosmic Ray | 8.10.0 | 1.367 trocas nas regras de dinheiro, assinatura, extrato e estoque | `DIRECT_TOOL_FALLBACK` | Resultado abaixo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 245 sinais, 13 em arquivos desta onda. Um verdadeiro: uma constante sem uso, removida |
| Derivanta (framework) | `4858964` | Controles negativos e duas revisões independentes | `AGENT_LED_METHOD` | 80 proteções novas, todas vigiadas ao final; as revisões acharam FIN-01 a FIN-14, ASS-01 a ASS-08 e EST-01 a EST-04 |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

Nenhum defeito novo nas ferramentas.

### Mutação das regras de dinheiro

| Arquivo | Trocas | Percebidas |
| --- | ---: | ---: |
| `finance.py` | 708 | 623 |
| `billing.py` | 330 | 292 |
| `bank_statement.py` | 286 | 231 |
| `stock.py` | 43 | 43 |

Das 178 trocas que passaram, 109 estão em anotação de tipo, que o Python não executa. As outras não mudam o resultado
ou mexem em limites escolhidos, como 5.000 linhas por extrato.

A primeira passada mostrou beiradas sem teste: o mês que começa em novembro, um dia bem anterior ao fechamento, os anos
2000 e 2100 no extrato, dois horários no mesmo aviso e cartão no meio de outros números. O código já estava certo nesses
casos. Agora há teste para cada um.

No Windows, a ferramenta precisa de `PYTHONUTF8=1`. Sem isso, uma falha de teste com acento é contada como erro da
própria ferramenta.

### Controles negativos

Duas das 80 proteções foram quebradas sem que nenhum teste reclamasse: lançamento de outra organização (NC-141) e aviso
sobre uma assinatura que não começou aqui (NC-181). As proteções já funcionavam. Faltava o teste, e agora existe. A
NC-136 já era vigiada, mas por um arquivo de testes diferente do escolhido na primeira passada.

## v1.6.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (`1f90288`) | Auditoria estática das mudanças desde a v1.5.0 | `NATIVE_EXECUTED` | Um sinal em teste novo, verdadeiro: a recusa de convite só conferia o código HTTP. Corrigido |
| Cosmic Ray | 8.10.0 | 123 trocas nas regras de acesso do portal | `DIRECT_TOOL_FALLBACK` | Resultado abaixo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 231 sinais. Um verdadeiro: a regra de quem alcança um paciente estava escrita em dois arquivos. Agora está em um |
| Derivanta (framework) | `4858964` | Controles negativos e duas revisões independentes | `AGENT_LED_METHOD` | 56 proteções novas, todas vigiadas ao final; as revisões acharam POR-01 a POR-21 |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

### Defeito achado na Assertiva

Ao comparar com uma versão que tinha outras capturas de tela, a Assertiva leu as imagens como texto e mostrou um erro por
arquivo. No Linux, a mesma chamada interromperia a auditoria. A correção, com teste, está em
[Assertiva #118](https://github.com/Soturine/Assertiva/pull/118). O resultado desta auditoria não mudou por causa disso.

### Mutação das regras de acesso

| Situação das 123 trocas | Quantas |
| --- | ---: |
| Percebidas na primeira passada | 57 |
| Percebidas depois de casos novos | 62 |
| Em anotação de tipo, que o Python não executa neste arquivo | 44 |
| Em prazos e limites configurados, como 7 dias ou 3 pedidos | 14 |
| Sem efeito possível no resultado | 3 |

Faltava conferir um prazo que já passou. Os 14 valores são escolhas do produto: um teste que os repetisse só copiaria o
número.

### Controles negativos

Quatro das 56 proteções foram quebradas sem que nenhum teste reclamasse: convite vencido (NC-86), sessão vencida (NC-93),
retirada por quem não tem relação com o paciente (NC-112) e o mesmo aviso registrado duas vezes (NC-124). As proteções já
funcionavam. Faltava o teste, e agora existe.

## v1.5.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (`1f90288`) | Auditoria estática das mudanças desde a v1.4.0 | `NATIVE_EXECUTED` | Nove grupos de sinais. Um verdadeiro: um teste aceitava qualquer recusa. Corrigido |
| Assertiva com Cosmic Ray | idem | Mutação pela ferramenta | `BLOCKED` | Só funciona rodando a suíte inteira junto, que passa do limite de tempo |
| Cosmic Ray | 8.10.0 | 194 trocas nas respostas do formulário e 725 na ordem de leitura da página | `DIRECT_TOOL_FALLBACK` | Resultado abaixo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 220 sinais. Quatro de complexidade em arquivos novos, nenhum defeito |
| Derivanta (framework) | `4858964` | Controles negativos e duas revisões independentes | `AGENT_LED_METHOD` | 39 proteções novas, todas vigiadas ao final; as revisões acharam a maior parte dos REC-06 a REC-20 |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

### Mutação

| Situação das trocas | Respostas do formulário | Ordem de leitura |
| --- | ---: | ---: |
| Total | 194 | 725 |
| Percebidas na primeira passada | 156 | 479 |
| Percebidas depois de casos novos | 172 | 551 |
| Não percebidas | 22 | 174 |

- **Formulário.** Nenhum teste conferia o próprio limite: nota 0 e 10, texto com o tamanho máximo, todas as opções
  marcadas, data sem traços. Agora conferem. Das 22 que restam, 11 são anotação de tipo e 11 não mudam o resultado.
- **Ordem de leitura.** Faltava conferir a distância entre as palavras e quando algo é coluna ou tabela. Das 174 que
  restam, 72 mexem em limites de tamanho e de inclinação da folha, calibrados pela
  [medição de leitura](../../validation/document-reading.md), que esta rodada não inclui. As outras não foram julgadas
  uma a uma.
- O Cosmic Ray marcou como inválidas trocas que os testes tinham reprovado, porque não leu os acentos da saída no
  Windows. Elas contam aqui como percebidas.

### Controles negativos

Das 39 proteções novas, três foram quebradas sem que nenhum teste reclamasse: NC-40, NC-55 e NC-60. Ganharam teste, e a
lista fechou em 39 de 39.

### O que nenhuma ferramenta mostrou

A suíte completa reprovou uma das correções da revisão: o serviço passou a encerrar a transação do pedido, o que o
projeto proíbe. A rota assumiu esse papel. As jornadas completas no navegador mostraram o REC-22, que dependia de dois
pedidos ao mesmo tempo. Rodar só os testes próximos da mudança não teria mostrado nenhum dos dois.

## v1.4.0

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (`80fdc5d`) | Auditoria estática das mudanças desde a v1.3.1 | `NATIVE_EXECUTED` | Dois testes de recusa conferiam só o código HTTP. Reforçados |
| Assertiva | idem | Suíte completa dentro da ferramenta | `BLOCKED` | Passou do limite de 900 s em máquina ocupada. A suíte rodou fora dela |
| Assertiva com Cosmic Ray | idem, 8.10.0 | Mutação das regras de plano, módulo e estado | `NATIVE_EXECUTED`, parcial | 83 de 106 trocas em 15 min |
| Cosmic Ray | 8.10.0 | As mesmas 106 trocas, com o teste rápido e sem a preparação da suíte | `DIRECT_TOOL_FALLBACK` | Completa em cerca de 5 min; resultado abaixo |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` | `NATIVE_EXECUTED` | 205 sinais, triados abaixo |
| Derivanta (framework) | `4858964` | Controles negativos e revisão independente | `AGENT_LED_METHOD` | 38 de 38 proteções vigiadas; seis defeitos novos achados pela revisão |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder nesta onda | `NOT_APPLICABLE` | |

## Mutação das regras de plano

| Situação das 106 trocas | Quantas |
| --- | ---: |
| Percebidas na primeira passada | 42 |
| Percebidas depois de dois casos novos | 49 |
| Em anotação de tipo, que o Python não executa neste arquivo | 55 |
| Sem efeito possível no resultado | 2 |

As sete que faltavam eram reais: nenhum teste conferia os limites do plano Clínica, e um estado vazio abriria a
organização se a comparação mudasse. As 55 em anotação apareceram na Assertiva como defeito não percebido, com gravidade
alta. É uma lacuna da ferramenta, registrada em [Assertiva #117](https://github.com/Soturine/Assertiva/issues/117).

## Sinais e julgamento

| Origem | Sinal | Julgamento |
| --- | --- | --- |
| Assertiva | Teste de recusa que só confere o código HTTP | Verdadeiro em dois testes novos. Agora conferem o código do erro, a sessão e que a resposta não revela quais organizações existem |
| Assertiva | Rotas sem teste visível | Falso positivo conhecido: a matriz de autorização monta os endereços ao rodar |
| Engine, cópias | 107 | A lista de tabelas se repete de propósito entre a migração, que é imutável, e o código. Um teste compara as duas |
| Engine, complexidade | 79 | Sinal, não defeito. É a mesma quantidade da v1.3.0 |
| Engine, definições sem uso | 16 | Contratos de integração e tratadores registrados por decorador |

## Controles negativos

Cada proteção foi quebrada em cópia descartável e os testes rodaram contra ela. Nada quebrado foi publicado. A cópia
intacta passa antes, e só conta teste reprovado.

A primeira passada deu 29 de 29, mas três eram falsas: a pasta temporária estava bloqueada e o erro de ambiente contava
como detecção. O verificador passou a exigir base verde e a ignorar erro que não seja reprovação. Repetida, a lista
fechou em 29 de 29. As nove proteções criadas depois da revisão independente também são percebidas.

A lista está em [negative-controls.json](negative-controls.json).

## O que a revisão independente mostrou

Um segundo agente leu o código sem ver as conclusões do primeiro e reproduziu cinco falhas pela API, duas delas críticas
(SAAS-11 e SAAS-12 nos [achados](FINDINGS.md)). As duas existiam apesar de toda a suíte verde e dos controles negativos:
o controle negativo mostra que um teste vigia uma proteção, não que falta uma proteção.
