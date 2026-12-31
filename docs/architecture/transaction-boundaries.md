# Fronteiras transacionais

## Objetivo

Cada caso de uso deve abrir uma sessão, coordenar `add`/`flush`, confirmar uma vez e fazer rollback
integral em erro. Repositories não devem decidir isoladamente quando uma operação composta termina.

## Estado v0.8.8

Repositories, services, integrações e reports não executam mais `commit()`; eles adicionam objetos e
usam `flush()` somente quando precisam materializar ID, constraint ou valor do banco. O dependency
`get_db` é o limite padrão da requisição e confirma uma vez depois de a rota retornar. Exceções fazem
rollback integral, inclusive de auditoria já materializada por `flush()`.

O login negado é uma exceção explícita no limite da aplicação: a própria rota confirma uma única vez
o contador e o evento de segurança antes de lançar o erro HTTP. Não há objeto clínico nessa unidade
de trabalho. O seed também confirma explicitamente porque não pertence ao lifecycle de request.

## Contrato

1. rota valida autorização e payload;
2. serviço executa o caso de uso na sessão recebida;
3. repositories adicionam e executam `flush`;
4. serviço registra auditoria na mesma sessão;
5. o limite route/application confirma a operação uma única vez;
6. qualquer exceção executa rollback e não deixa evento órfão.

Testes de falha depois de persistência intermediária provam rollback conjunto para prescrição,
auditoria, grant e break-glass. Novos workflows de protocolo, farmácia e Research devem repetir o
mesmo contrato; `commit()` dentro de service/repository é regressão arquitetural.

## Gravar antes de responder

No padrão do FastAPI, uma dependência com `yield` termina **depois** de a resposta sair. Até a v1.6.0 o commit acontecia
nesse momento: se o banco recusasse, quem pediu já tinha recebido 200 ou 201. Desde a v1.7.0 toda rota recebe a sessão
por `DbSession`, declarado uma única vez em `backend/app/database/session.py` com `scope="function"`, e o commit termina
antes da resposta. `tests/test_commit_before_response.py` percorre todas as rotas e recusa qualquer outra forma de pedir
a sessão.
