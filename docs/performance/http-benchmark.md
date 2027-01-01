# Desempenho HTTP

Uma medição local feita em 2027-01-01 com `scripts/benchmark_http.py`, no commit `34acb25`. Ela não prevê a capacidade em
produção.

## Condições

PostgreSQL 18.7 em contêiner e uma API. Banco novo com 1.000 pacientes, 8.000 eventos de auditoria e 2.000 relatórios
sintéticos. 12 rodadas por rota, depois do aquecimento.

## Um cliente por vez

| Rota | Consultas | p50 (ms) | p95 (ms) | Resposta |
| --- | --- | --- | --- | --- |
| `/api/reports` | 7 | 27,8 | 30,7 | 75 KB |
| `/api/patients` | 7 | 19,4 | 21,0 | 3 KB |
| `/api/patients/1` | 8 | 16,9 | 17,5 | 1 KB |
| `/api/patients/1/knowledge-bundle` | 14 | 23,1 | 24,8 | 3 KB |
| `/api/medications` | 6 | 20,1 | 21,6 | 111 KB |
| `/api/dashboard` | 17 | 28,0 | 33,5 | menos de 1 KB |
| `/api/audit` | 8 | 27,3 | 30,8 | 37 KB |
| `/api/protocols` | 5 | 13,6 | 15,1 | 27 KB |

- Listas vêm em páginas. Em relatórios, a página tem até 100 itens, e o total vai no cabeçalho `X-Total-Count`.
- Uma das consultas de cada rota informa ao banco a instituição da sessão, para a segunda barreira de isolamento. O teste
  usa o dono das tabelas, então mede essa consulta, mas não o custo das políticas.

## Vários clientes

Oito clientes com sessões próprias misturam leitura e checagem de prescrição por 12 segundos.

| Medida | 1 cliente | 8 clientes |
| --- | --- | --- |
| Pedidos por segundo | 34,1 | 51,4 |
| Leitura, p50 / p95 (ms) | 21,1 / 30,3 | 112,7 / 165,6 |
| Checagem, p50 / p95 (ms) | 55,3 / 68,1 | 236,9 / 306,6 |
| Falhas | 0 | 0 |

Um único processo da API chega perto do limite com poucos clientes: oito fazem uma vez e meia o trabalho de um,
esperando mais. O cliente do teste divide a mesma máquina, o que piora o número.

## Leitura de documentos

O pior caso de teste, um texto longo e repetitivo, leva 1,3 s.

## Repetir

Use um banco vazio e descartável:

```powershell
.\.venv\Scripts\python scripts\benchmark_http.py --patients 1000 --records 8000 --rounds 12 --workers 8 --seconds 12 --database-url "postgresql+psycopg://usuario:senha@127.0.0.1:5432/bench"
```

`--source-root <pasta>` mede outra cópia do código com o mesmo programa.
