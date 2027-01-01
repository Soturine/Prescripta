# Consultas ao banco

Medido em 2027-01-01, na preparação da v2.0.0, para achar o que fica lento conforme o histórico cresce. Os dados são
fictícios e gerados para a medida.

## Antes e depois

Tempo de resposta em milissegundos: metade dos pedidos até o primeiro número, 95% até o segundo. Duas organizações, cada uma
com 2.000 pacientes, 20.000 horários, 20.000 registros, 2.000 checagens e 50.500 eventos de auditoria.

| Tela | Antes | Depois | O que mudou |
| --- | --- | --- | --- |
| Painel | 1577 / 1729 | 62 / 75 | Conta alertas sem ler a checagem inteira |
| Financeiro, relatório de 30 dias | 710 / 930 | 91 / 109 | A soma por serviço é feita no banco |
| Financeiro, relatório de 180 dias | 2519 / 5239 | 204 / 240 | O mesmo |
| Financeiro, conferência | 1831 / 2111 | 247 / 317 | Lê só os valores comparados |
| Portal, 100 itens liberados | 642 / 668 | 43 / 51 | De 506 consultas para 13 |
| Linha do tempo, 100 itens | 282 / 432 | 70 / 74 | De 101 consultas para 21 |
| Farmácia, 100 intervenções | 230 / 245 | 21 / 23 | De 208 consultas para 6 |
| Agenda, indicadores de 31 dias | 579 / 709 | 85 / 226 | Lê só os quatro campos usados |
| Cadastrar paciente | 103 / 264 | 38 / 47 | Procura repetido pela data de nascimento ou idade |

Com dez organizações do mesmo tamanho, a lista dos próprios rascunhos caiu de 174 para 33 ms com o índice novo por autor.

## O que continua mais lento

- Procurar por texto livre na auditoria: 204 / 374 ms. O banco percorre todos os eventos da organização.
- Cobranças a vencer em sete dias: 149 / 445 ms.
- A semana inteira de uma agenda cheia, com 896 horários: 114 / 262 ms.

## Como foi medido

PostgreSQL 18.7 em contêiner, com a configuração padrão e a política por organização ligada. Um pedido por vez, dentro do
processo: não mede rede nem muita gente ao mesmo tempo. A máquina tinha outros programas abertos, e a variação foi grande. O
número de consultas é mais confiável do que o tempo. Os tempos de "depois" são de uma cópia com as mesmas correções, antes de
entrarem no código.

`backend/tests/test_query_growth.py` reprova se o portal, as conexões, a linha do tempo ou o painel voltarem a consultar o banco
item por item.
