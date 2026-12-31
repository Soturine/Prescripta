# Uso das ferramentas do ecossistema

Como cada ferramenta foi usada nesta rodada. **Nativo** quer dizer que a própria ferramenta rodou e gerou o
resultado. **Conduzido** quer dizer que um agente aplicou o método dela.

| Ferramenta | Versão | Uso | Classe | Resultado |
| --- | --- | --- | --- | --- |
| Assertiva | 1.10.0 (`80fdc5d`) | Auditoria estática, suíte e mutação do cálculo de dose, em `27157eb` | `NATIVE_EXECUTED` | 39 de 39 mutantes mortos; achou uma falha real na suíte |
| Derivanta Engine | 0.1.0 (`809de3c`) | `inspect` do repositório | `NATIVE_EXECUTED` | 194 sinais, triados abaixo |
| Derivanta (framework) | `4858964` | Controles negativos, matriz de aceite e revisão independente | `AGENT_LED_METHOD` | 22 de 22 proteções vigiadas |
| VozNativa, functional-test-designer, functional-test-executor, product-backlog-designer | | Sem pergunta que ajudassem a responder aqui | `NOT_APPLICABLE` | |
| "Levanta" | | Não existe repositório com esse nome na conta | `NOT_APPLICABLE` | |

## Mutação do cálculo de dose

Na 1.2.1 a mesma ferramenta matou 13 de 39 mutantes, com três arquivos de teste escolhidos à mão. Agora um
único arquivo, `test_dose_calculator.py`, mata os 39. O valor do limite por peso, que ninguém conferia, é
conferido por número.

```bash
assertiva audit <clone> --execute --python <python do projeto> --timeout-s 1800 \
  --mutate backend/app/services/dose_calculator.py \
  --mutate-tests backend/tests/test_dose_calculator.py \
  --mutation-budget time=20m,workers=3
```

A primeira tentativa terminou como `BLOCKED`, porque o ambiente não tinha pytest. A ferramenta não chamou isso
de aprovado.

## O que as ferramentas mostraram

| Origem | Sinal | Julgamento |
| --- | --- | --- |
| Assertiva, suíte completa | 231 testes falhando com o mesmo erro de banco | **Verdadeiro.** Um teste novo carregava a configuração da suíte pela segunda vez e trocava o banco da API. A suíte dividida em partes escondia isso; a CI, em processo único, teria reprovado. Corrigido, com trava |
| Assertiva, verificações fracas | Testes que só conferem o código do erro | Sinal estático. Os testes novos de recusa conferem também o que ficou gravado |
| Assertiva, 97 operações sem teste | Rotas não vistas em texto literal | Falso positivo conhecido: a matriz de autorização monta os endereços ao rodar e chama as 248 |
| Engine, definições sem uso | 16 | Uma era sobra desta rodada e saiu. As demais são contratos de integração |
| Engine, complexidade e cópias | 79 e 99 | Sinal, não defeito. A redução ficou restrita ao que esta versão já precisava mudar: o motor de risco perdeu um caminho duplicado |
| Engine, CI | Dois passos que não bloqueiam | Falso positivo de contexto: um passo seguinte exige o resultado |

Nenhum defeito reproduzível foi encontrado nas ferramentas nesta rodada, então nada foi enviado a elas. Fica
uma observação: diante de um erro em série, o relatório da Assertiva diz o tipo e o lugar, mas não a mensagem.
"Tabela não existe" teria encurtado o diagnóstico.

## Controles negativos

Cada proteção foi quebrada em uma cópia descartável e os testes rodaram contra ela. Nada quebrado foi
publicado. Na primeira passada, 20 de 22 quebras foram percebidas. As duas que passaram viraram teste:

- **NC-17:** aceitar uma segunda leitura do mesmo laudo podia apagar o que já tinha sido aceito.
- **NC-23:** a trava que impede reserva dupla podia sumir da migração. A suíte monta o banco pelos modelos, que
  têm a trava, e `alembic check` não compara esse tipo de regra. Um teste agora migra um banco de verdade e
  compara travas e políticas.

A lista completa, com o primeiro teste que acusa cada quebra, está em [negative-controls.json](negative-controls.json).
