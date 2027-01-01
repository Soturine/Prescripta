# Desempenho HTTP

Uma medição local feita em 2027-01-01 com `scripts/benchmark_http.py`, na v2.1.0 antes da tag. Ela não prevê a capacidade em
produção.

## Condições

PostgreSQL 17 em contêiner, com os dados em memória, e uma API no Windows 10, em um processador de 12 núcleos
lógicos. Banco novo com 1.000 pacientes, 8.000 eventos de auditoria e 2.000 relatórios sintéticos. 12 rodadas por rota, depois do aquecimento. A v2.0.1 e a v2.1.0 rodaram alternadas, duas vezes cada uma, com os mesmos
dados e na mesma máquina. As tabelas mostram a segunda volta. O computador fazia outras tarefas leves ao mesmo tempo.

## Um cliente por vez

| Rota | Consultas | v2.0.1: p50 / p95 (ms) | v2.1.0: p50 / p95 (ms) | Resposta |
| --- | --- | --- | --- | --- |
| `/api/patients` | 8 | 22,6 / 25,6 | 23,3 / 30,6 | 3 KB |
| `/api/patients/1` | 8 | 17,7 / 19,0 | 18,0 / 19,3 | 1 KB |
| `/api/patients/1/knowledge-bundle` | 14 | 25,6 / 27,9 | 25,3 / 27,7 | 3 KB |
| `/api/medications` | 7 | 22,3 / 24,5 | 22,2 / 24,1 | 111 KB |
| `/api/dashboard` | 17 | 29,2 / 32,4 | 30,6 / 34,5 | menos de 1 KB |
| `/api/audit` | 8 | 28,3 / 29,4 | 28,2 / 32,1 | 37 KB |
| `/api/reports` | 7 | 29,1 / 31,4 | 28,2 / 32,3 | 75 KB |
| `/api/protocols` | 5 | 14,3 / 15,6 | 14,0 / 15,7 | 27 KB |

A diferença entre as versões é menor que a variação entre duas voltas da mesma versão. O número de consultas é igual.

- Listas vêm em páginas. Em relatórios, a página tem até 100 itens, e o total vai no cabeçalho `X-Total-Count`.
- Uma das consultas de cada rota informa ao banco a instituição da sessão, para a segunda barreira de isolamento. O teste
  usa o dono das tabelas, então mede essa consulta, mas não o custo das políticas.

## Vários clientes

Oito clientes com sessões próprias misturam leitura e checagem de prescrição por 12 segundos.

| Medida, com 8 clientes | v2.0.1 | v2.1.0 |
| --- | --- | --- |
| Pedidos por segundo | 50,9 | 54,7 |
| Leitura, p50 / p95 (ms) | 116,7 / 163,1 | 109,0 / 160,8 |
| Checagem, p50 / p95 (ms) | 234,6 / 436,2 | 215,4 / 360,0 |
| Falhas | 0 | 0 |

Um único processo da API chega perto do limite com poucos clientes: em medida anterior, oito fizeram uma vez e meia o trabalho de um,
esperando mais. O cliente do teste divide a mesma máquina, o que piora o número.

## Leitura de documentos

O pior caso de teste, um texto longo e repetitivo, leva 1,3 s.

## Repetir

Use um banco vazio e descartável:

```powershell
.\.venv\Scripts\python scripts\benchmark_http.py --patients 1000 --records 8000 --rounds 12 --workers 8 --seconds 12 --database-url "postgresql+psycopg://usuario:senha@127.0.0.1:5432/bench"
```

`--source-root <pasta>` mede outra cópia do código com o mesmo programa.
