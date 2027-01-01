# Uso das ferramentas do dono na v2.1

Rodada de 2027-01-01, na cópia `qa/dogfood`, sobre o que mudou desde a v2.0.0. Base: `4b3db38`. Tudo local, com dados
inventados, no Windows 10 com Python 3.12.

**Nativo** quer dizer que a própria ferramenta rodou e gerou o resultado. **Conduzido** quer dizer que um agente aplicou o
método à mão. Os achados anteriores estão em [FINDINGS.md](FINDINGS.md) e não se repetem aqui.

## Resumo

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (`f15d453`) | Auditoria estática desde a v2.0.0 | `NATIVE_EXECUTED` | Nenhum defeito do produto. Quatro sinais nos testes novos, todos sem efeito |
| Assertiva com Cosmic Ray 8.10.0 | a mesma | Mutação em cinco alvos | `NATIVE_EXECUTED` | Falhas de teste em primeiros passos, calendário e conta externa. Testes novos |
| Controles negativos | | 14 trocas na transferência da 1.9 e no isolamento, com PostgreSQL 17 próprio | `AGENT_LED_METHOD` | 11 percebidas, 3 não. A linha de base achou um defeito real na demonstração |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect --maintainability` e `compare` com a v2.0.0 | `NATIVE_EXECUTED` | De 211 para 223 sinais. Nenhum defeito |
| Derivanta (framework) | `4858964` | Só a ideia dos controles negativos | `AGENT_LED_METHOD` | Ver acima |
| functional-test-designer | 2.10.0 (`aa9aa22`) | Quatro jornadas novas | `NATIVE_EXECUTED` | 23 casos e uma pergunta de produto |
| functional-test-executor | 0.3.0 (`a868290`) | Os 23 casos no navegador | `NATIVE_EXECUTED` | 22 aprovados e um sem veredito, por ser exploratório |
| VozNativa | 0.110.0rc1 (`519636d`) | Textos novos em português | `NATIVE_EXECUTED` | Nenhum erro real. Quatro avisos errados, corrigidos na ferramenta |
| product-backlog-designer | 0.10.0 (`f620689`) | | `NOT_APPLICABLE` | Não havia requisito novo para detalhar |
| Levanta | | | `BLOCKED` | O repositório não existe na conta. Nada foi executado |

Nas ferramentas, o texto do que foi julgado, desenhado e roteirizado é de um agente. O que a ferramenta fez foi executar,
conferir e recusar.

## O que foi corrigido no Prescripta

| Problema | Como apareceu | Correção |
| --- | --- | --- |
| **A carga da demonstração falhava em PostgreSQL.** Ela marcava o mesmo paciente com dois profissionais na mesma hora, e o banco recusava. O SQLite aceita. Entrou depois da v2.0.1, em `c171c6b` | Linha de base dos controles negativos | `063fec8`, com teste que falhou antes e passa também no SQLite |
| A tela da agenda dizia que o lembrete era simulado, mesmo quando o e-mail saía de verdade | Leitura das telas para desenhar os casos | `1a124be`, nos três idiomas. O teste falhou antes |
| Matriz, limitações, operação e os três README diziam que nada sai e que não há calendário externo | A mesma leitura | `815f609` |
| Um teste do calendário só passava quando rodava de `backend/` | Execução da Assertiva | `30df4ee` |

### Testes que faltavam

O código estava certo. Nada avisaria se deixasse de estar.

| O que não era vigiado | Commit |
| --- | --- |
| Primeiros passos: o trabalho de outra clínica fechar um passo; o passo do e-mail | `a789ca3` |
| Calendário: trocar o início com o fim do evento; local; estado; linha no limite de 75 octetos | `e035945` |
| Calendário: desligar o de um colega; a janela de 30 dias atrás a 180 à frente | `4e1f23f` |
| Produto com dois princípios ativos, ligado a um só: o outro, desconhecido, precisa aparecer como falta | `2d9b448` |
| Conta externa: desligar a própria e levar junto a do colega | `e422790` |

## Assertiva

### Auditoria estática

```bash
assertiva audit D:/prescripta-dogfood --changed-since v2.0.0 --output json
```

94,5 segundos, saída 0. Os totais são do projeto inteiro: 167 respostas de erro conferidas só pelo código, 81 recusas sem olhar
o que ficou gravado, 31 conferências fracas em Python e 38 em JavaScript. Só os testes novos foram julgados.

**Falso positivo:** ela diz que `GET` e `DELETE /api/clinic/calendar-feed` não têm teste. Têm: o endereço está em uma
constante, e a ferramenta só lê endereço escrito na própria chamada. Ela declara esse limite.

### Mutação

```bash
assertiva audit CLONE --execute --mutate ARQUIVO --mutate-tests TESTE \
  --mutation-authorize full --mutation-budget workers=3 --output json
```

Cada rodada usou um clone descartável, com `pytest.ini` restrito aos testes citados. Amostras com semente 7.

| Alvo | Mutantes | Percebidos | Tempo | Leitura |
| --- | --- | --- | --- | --- |
| `first_steps.py` | 18 (todos) | 14 | 264 s | Três dos quatro pediam teste |
| `first_steps.py`, depois dos testes | 18 (todos) | 18 | 139 s | Nenhum restou |
| `domain/ical.py` | 73 (todos) | 37 | 759 s | 22 dos 36 restantes trocam só a anotação de tipo |
| `calendar_feed.py` | 60 de 138 | 34 | 455 s | 8 dos 26 restantes são anotação de tipo. Cinco misturavam o calendário de duas pessoas |
| `clinical_terms.py` e `dose_intelligence.py` | 90 das linhas mudadas | 33 | 1.390 s | **Número pessimista**, explicado abaixo |
| `identity_provider.py` | 60 de 284 | 30 | 638 s | 13 dos 30 restantes são anotação de tipo |

Os testes novos de calendário, termos clínicos e conta externa foram conferidos com trocas à mão, não com nova mutação.

**Sobre o motor clínico.** A maioria das trocas não percebidas está na leitura de reações dentro de uma frase. A seleção de
testes deixou de fora `test_review_is_final.py`, que cuida disso. Com ele, apagar essa leitura reprova três testes. Foi erro da
seleção, não do Prescripta. Os 90 mutantes não foram repetidos com a seleção certa.

**Falso negativo:** nenhum mutante troca o início do evento com o fim. Essa troca, feita à mão, passava em todos os testes antes
de `e035945`.

**Na ferramenta:** `--mutate-tests` é indicado para quando a suíte é longa demais, mas `--execute` ainda a roda inteira uma
vez. Por isso os clones.

## Controles negativos

Feitos à mão, um por vez, em cópia descartável. A Assertiva não recebe endereço de banco sem um arquivo de consentimento, que
só o dono pode escrever.

| Troca | Percebida? |
| --- | --- |
| Aceitar qualquer versão de origem | Sim |
| Aceitar origem igual ao destino | Sim |
| Não travar o destino durante a cópia | **Não** |
| Não comparar o que chegou | Sim |
| Não procurar regra desligada no fim | **Não** |
| Não conferir a separação entre clínicas | Sim |
| Não acertar a numeração | Sim |
| Descartar valores sem avisar | Sim |
| Refazer o resumo de uma checagem alterada | Sim |
| Calendário sem filtro de organização | **Não** |
| Calendário sem filtro de pessoa | Sim |
| Calendário sem declarar a organização ao banco | Sim |
| A organização passar para a próxima transação | Sim |
| Não declarar de novo depois de gravar | Sim |

O filtro de organização do calendário é uma segunda barreira: a conta pertence a uma clínica só, e o filtro de pessoa já
separa. As outras duas pedem teste: uma com duas conexões ao mesmo tempo, e outra com uma regra desligada no destino.

## Derivanta Engine

```bash
derivanta-engine inspect D:/prescripta-dogfood --maintainability --format json
```

40,7 segundos, saída 0. Em relação à v2.0.0: 17 sinais novos, 206 mantidos e 5 que sumiram. Nenhum ciclo entre módulos.

- **Duplicação:** de 105 para 111. Há nomes em comum entre as tabelas de `prescribing_policy` e as do estado clínico. Não achei
  divergência entre elas.
- **Complexidade:** de 93 para 98. Os maiores são `scripts/test_in_parts.py` (27) e a conferência do JSON importado (20).
- **Falso positivo:** `provider_rule` aparece como sem uso. É um tratador registrado por decorador.
- **Autorização:** a ferramenta não analisa. Quem cobre isso é a [matriz de autorização](../../security/authorization-matrix.csv).

## Jornadas: desenho

Entrada: `sign-in.md`, `messages.md` e os textos das telas. O desenho tem 19 casos da base e 4 acrescentados, em quatro jornadas:
recuperar a senha por e-mail, entrar com conta externa, ler a agenda no calendário e os primeiros passos de uma clínica nova.
A conferência final levou 3 segundos.

A ferramenta recusou quatro itens. Dois eram frases mal escritas ou campo errado meu. Dois foram discutíveis: uma afirmação tida como
dupla, e um passo que citava a mensagem da tela com "não" e foi lido como o contrário do esperado. O segundo foi
corrigido na ferramenta.

## Jornadas: execução

Servidor próprio com SQLite temporário, servidor de e-mail e provedor OpenID Connect fictícios, no Chromium.

| Rodada | Resultado | Causa das falhas |
| --- | --- | --- |
| Três de preparo, uma delas com 4 casos | Com falhas | Ambiente e roteiro |
| r1 | 22 de 23 | Roteiro: conta já usada por outro caso |
| r2 | Interrompida | Começou antes de o servidor responder |
| r3 | 23 de 23 | |
| r5 | 22 de 23 | Roteiro: faltava voltar ao menu para sair |
| r6 | 23 de 23, em 2,4 min | |

**Verde não bastou.** Um segundo agente, do mesmo modelo e em outra sessão, revisou a r3 e recusou 11 dos 23 casos. O mais grave: o
provedor fictício nunca mandava o mesmo e-mail da conta, e o caso era justamente esse. O roteiro foi corrigido, a r6 rodou, e a
segunda revisão aprovou 22. Não é revisão de uma pessoa, nem de outro modelo.

No caso do endereço vencido, a data foi recuada no banco temporário, em vez de esperar uma hora.

Nenhum defeito do produto apareceu nas quatro jornadas.

## VozNativa

```bash
python -m voznativa diagnose ARQUIVO
python -m voznativa patterns ARQUIVO
```

De 2,5 a 4 segundos por arquivo, saída 0. Entraram cinco guias de operação, três do usuário e 164 textos novos da interface.
Nenhum erro real. Quatro avisos errados: três vezes "à 1.3.0" ou parecido, e uma concordância lida no meio de uma frase
quebrada em duas linhas. Houve também um sinal fraco de estilo, sem correção a fazer. Com a correção da ferramenta, os dois arquivos ficam sem aviso.

## O que foi para as ferramentas

| Repositório | Contribuição | Estado |
| --- | --- | --- |
| VozNativa | [#113](https://github.com/Soturine/VozNativa/pull/113): crase antes de número de versão e frase quebrada em linhas | Integrado (`ba0ae3b`), CI verde |
| functional-test-designer | [#20](https://github.com/Soturine/functional-test-designer/pull/20): mensagem citada com "não" deixa de ser lida como contradição | Integrado (`24ac108`), CI verde |
| Assertiva | [#119](https://github.com/Soturine/Assertiva/pull/119): o guia avisa que a suíte inteira ainda roda uma vez | Integrado (`7a3de9f`), CI verde |
| Derivanta Engine | [#35](https://github.com/Soturine/Derivanta-Engine/pull/35), que já existia | **Aberto.** A CI não começa por cobrança ou limite de gasto da conta. Não foi integrado |

Comparei a #35 com a `main` neste repositório: os mesmos 223 sinais, e 86 deles passam a dizer o tamanho das duas tabelas. Os testes
dela não rodaram aqui por falta de dependências no ambiente.

Todas são de baixo risco, com teste ou só documentação, e sem nada do Prescripta no texto.

## Em aberto

| Assunto | Quem decide |
| --- | --- |
| Recuperar a senha desliga a conta externa e as sessões, mas **o endereço do calendário continua respondendo**. Confirmado na r6. Quem invadiu a conta pode ter guardado esse endereço | Produto |
| O botão "Enviar o endereço" pode ser lido como mandar o próprio endereço. "Receber o e-mail" seria mais claro | Produto |
| O calendário e os primeiros passos não têm página no guia do usuário | Documentação |
| Teste para a trava do destino e para regra desligada na transferência | Desenvolvimento |
| Cobrança da conta do GitHub, que impede a CI da Derivanta Engine | Dono |

## Não executado

- Mutação de `account_mail.py`. Estava na fila e deu lugar à repetição dos primeiros passos.
- Mutação de `transfer_from_1_9.py`. No lugar dela, os controles negativos.
- Seis controles da transferência: regras diferentes no fim, `false` antigo, numeração de registro apagado, `--check` que grava,
  destino com dados e mensagem do banco exposta. Também não rodou o da origem aberta para escrita.
- Nova mutação do calendário, dos termos clínicos e da conta externa depois dos testes novos.
- Defeito plantado de propósito para ver o navegador reprovar.
- As jornadas em PostgreSQL, em celular, em inglês ou espanhol e com provedor ou servidor de e-mail reais.
- As suítes completas do servidor e da interface depois destes commits. Rodaram só os arquivos tocados.
- `product-backlog-designer` e Levanta.
