# Consulta em linguagem natural (experimental)

O recurso vem desligado: `PRESCRIPTA_RESEARCH_QUERY_ASSISTANT_ENABLED=false` é o padrão.
Preview não executa nada; execução exige ação humana separada sobre aquele preview imutável.

```text
linguagem natural → SQL proposto → parser AST → SELECT único → view agregada aprovada
→ instituição + estudo + snapshot injetados → budget/limit/timeout → execução auditada
```

O validador usa AST, não regex. Rejeita escrita/DDL/transação, múltiplas instruções,
UNION/INTERSECT/EXCEPT, joins, catálogos, tabelas diretas, colunas/funções não permitidas e custo
estimado acima da policy. A única view é `research_aggregate_comparisons`; seu conteúdo é
aggregate-only e herda supressão de células pequenas.

O sistema injeta placeholders nomeados de `institution_id`, `study_id` e
`dataset_snapshot_marker`, limita linhas, timeout e 200 kB de resultado, e grava somente hash da
pergunta, SQL normalizado, policy, resultado agregado e auditoria. SQL gerado nunca define escopo.

O piloto não deve ser habilitado com dados reais sem revisão de threat model, permissões read-only no
banco, observabilidade, teste de carga e aprovação institucional.

## Limites aplicados

O validador tem orçamento de nós e de profundidade e também rejeita CTE e subconsulta. No PostgreSQL, o preview roda
`EXPLAIN (FORMAT JSON)` em transação própria, só de leitura: custo total, linhas previstas, número de nós e relações
inesperadas bloqueiam a consulta. O custo do planejador é unidade relativa, não tempo.

A execução abre outra transação só de leitura, com `statement_timeout` e `lock_timeout` locais. Os testes de integração no
PostgreSQL provam a leitura do plano e a recusa de escrita pelo banco. O SQLite serve para testar o validador, não esses
controles.

Referências técnicas: [SQLGlot/AST](https://github.com/tobymao/sqlglot) e
[PostgreSQL `statement_timeout`](https://www.postgresql.org/docs/current/runtime-config-client.html).
