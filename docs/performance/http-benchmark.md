# Desempenho HTTP

Uma medição local feita em 2026-12-30 com `scripts/benchmark_http.py`, no commit `7dede79`. Ela não foi repetida depois
disso e não prevê a capacidade em produção.

## Condições

PostgreSQL 17 em container e uma API. Banco novo com 1.000 pacientes, 8.000 eventos de auditoria e 2.000 relatórios
sintéticos. 12 rodadas por rota, depois do aquecimento.

## Um cliente por vez

| Rota | Consultas | p50 (ms) | p95 (ms) | Resposta |
| --- | --- | --- | --- | --- |
| `/api/reports` | 5 | 27,3 | 30,1 | 75 KB |
| `/api/patients` | 5 | 19,6 | 22,1 | 2 KB |
| `/api/patients/1` | 6 | 19,2 | 21,5 | 1 KB |
| `/api/patients/1/knowledge-bundle` | 12 | 25,6 | 27,5 | 3 KB |
| `/api/medications` | 4 | 20,9 | 22,6 | 111 KB |
| `/api/dashboard` | 15 | 33,6 | 38,4 | não anotada |
| `/api/audit` | 5 | 23,1 | 27,4 | 40 KB |
| `/api/protocols` | 3 | 12,6 | 13,8 | 26 KB |

- Listas vêm em páginas. Em relatórios, a página tem até 100 itens, e o total vai no cabeçalho `X-Total-Count`.
- Uma das consultas de cada rota informa ao banco a instituição da sessão, para a segunda barreira de isolamento. O teste
  usa o dono das tabelas, então mede essa consulta, mas não o custo das políticas.

## Vários clientes

Oito clientes com sessões próprias misturam leitura e checagem de prescrição por 12 segundos.

| Medida | 1 cliente | 8 clientes |
| --- | --- | --- |
| Pedidos por segundo | 29,4 | 35,0 |
| Leitura, p50 / p95 (ms) | 18,2 / 28,1 | 100,8 / 172,5 |
| Checagem, p50 / p95 (ms) | 56,2 / 73,6 | 274,3 / 460,6 |
| Falhas | 0 | 0 |

Um único processo da API chega perto do limite com poucos clientes: oito fazem quase o mesmo trabalho que um, só que
esperando mais. O cliente do teste divide a mesma máquina, o que piora o número.

## Leitura de documentos

O pior caso de teste, um texto longo e repetitivo, leva 1,3 s.

## Repetir

Use um banco vazio e descartável:

```powershell
.\.venv\Scripts\python scripts\benchmark_http.py --patients 1000 --records 8000 --rounds 12 --workers 8 --seconds 12 --database-url "postgresql+psycopg://usuario:senha@127.0.0.1:5432/bench"
```

`--source-root <pasta>` mede outra cópia do código com o mesmo programa.
