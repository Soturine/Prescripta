# Uso das ferramentas do ecossistema

**Nativo** quer dizer que a própria ferramenta rodou e gerou o resultado. **Conduzido** quer dizer que um agente aplicou
o método dela.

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
