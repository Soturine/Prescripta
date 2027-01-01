# Desempenho HTTP, 1.2.1 e 1.3.0

Medição local em 2026-12-30 com `scripts/benchmark_http.py`. Serve para comparar as duas versões na mesma máquina,
não para prever a capacidade em produção.

## Condições

PostgreSQL 17 em container e uma API. Banco novo para cada versão, com 1.000 pacientes, 8.000 eventos de auditoria e
2.000 relatórios sintéticos. 12 rodadas por rota, depois do aquecimento. Base: tag `v1.2.1`. Atual: `7dede79`.

## Um cliente por vez

Cada célula mostra 1.2.1 → 1.3.0.

| Rota | Consultas | p50 (ms) | p95 (ms) | Resposta |
| --- | --- | --- | --- | --- |
| `/api/reports` | 3 → 5 | 93,8 → 27,3 | 280,3 → 30,1 | 1.507 KB → 75 KB |
| `/api/patients` | 4 → 5 | 23,3 → 19,6 | 26,2 → 22,1 | 2 KB → 2 KB |
| `/api/patients/1` | 5 → 6 | 20,0 → 19,2 | 23,8 → 21,5 | 1 KB → 1 KB |
| `/api/patients/1/knowledge-bundle` | 11 → 12 | 28,8 → 25,6 | 32,4 → 27,5 | 2 KB → 3 KB |
| `/api/medications` | 3 → 4 | 22,4 → 20,9 | 24,5 → 22,6 | 111 KB → 111 KB |
| `/api/dashboard` | 14 → 15 | 43,2 → 33,6 | 52,6 → 38,4 | igual |
| `/api/audit` | 4 → 5 | 30,0 → 23,1 | 32,1 → 27,4 | 40 KB → 40 KB |
| `/api/protocols` | 2 → 3 | 14,3 → 12,6 | 15,0 → 13,8 | 26 KB → 26 KB |

- **Relatórios** agora vêm em páginas de 100, com o total no cabeçalho `X-Total-Count`. A segunda consulta a mais é a
  contagem.
- Todas as rotas fazem **uma consulta a mais**: ela informa ao banco a instituição da sessão, para a segunda
  barreira de isolamento. O teste usa o dono das tabelas, então mede essa consulta, mas não o custo das políticas.
- As outras diferenças são de poucos milissegundos e podem ser variação da máquina. Não são um ganho atribuído a esta
  versão.

## Vários clientes

Oito clientes com sessões próprias misturam leitura e checagem de prescrição por 12 segundos.

| Medida | 1 cliente | 8 clientes |
| --- | --- | --- |
| Pedidos por segundo | 29,4 | 35,0 |
| Leitura, p50 / p95 (ms) | 18,2 / 28,1 | 100,8 / 172,5 |
| Checagem, p50 / p95 (ms) | 56,2 / 73,6 | 274,3 / 460,6 |
| Falhas | 0 | 0 |

Um único processo da API chega perto do limite com poucos clientes: oito fazem quase o mesmo trabalho que um, só que
esperando mais. O cliente do teste divide a mesma máquina e o mesmo processo, o que piora o número.

Na 1.2.1, a mesma carga devolveu 16 erros 500. A causa não era a concorrência: ao subir o servidor de verdade pela
segunda vez, a lista de medicamentos quebrava (CON-23). Por isso não há comparação de carga entre as versões.

## Leitura de documentos

O pior caso de teste, um texto longo e repetitivo, caiu de 20 s para 1,3 s. O tempo crescia com o quadrado do tamanho.

## Repetir

Use um banco vazio e descartável:

```powershell
.\.venv\Scripts\python scripts\benchmark_http.py --patients 1000 --records 8000 --rounds 12 --workers 8 --seconds 12 --database-url "postgresql+psycopg://usuario:senha@127.0.0.1:5432/bench"
```

`--source-root <pasta>` mede outra versão do código com o mesmo programa.
