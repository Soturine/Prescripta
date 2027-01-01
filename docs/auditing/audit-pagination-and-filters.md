# Paginação e filtros de auditoria

`GET /api/audit` retorna `items`, `page`, `page_size`, `total`, `total_pages`, `has_next` e
`has_previous`. A consulta de contagem deriva do mesmo statement filtrado usado na listagem.

Ação, recurso, risco, status, usuário e datas são colunas da tabela. Os demais filtros procuram texto no JSON de
detalhes, o que é mais lento em trilhas grandes.

O frontend mantém filtros na URL, apresenta o total e permite avançar ou retornar. Exportações
continuam recebendo o mesmo conjunto de filtros e são auditadas pelos serviços de relatório.
