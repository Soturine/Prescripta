# Backup e restauração

## Escopo

PostgreSQL é o alvo fora do modo local. SQLite serve somente à demo. Defina RPO/RTO, retenção,
região, criptografia, responsável e base legal antes de armazenar dados reais.

## Backup PostgreSQL

Use uma identidade de backup de privilégio mínimo e secret manager; nunca grave a URI no log.

```bash
pg_dump --format=custom --no-owner --no-acl --file=prescripta.dump "$DATABASE_URL"
sha256sum prescripta.dump > prescripta.dump.sha256
```

Criptografe o artefato em repouso, restrinja acesso, copie para domínio de falha separado e registre
timestamp, versão do schema/Alembic, tamanho, hash e política de expiração. O dump não deve entrar no
Git nem em artifacts públicos de CI.

## Teste de restauração

Restaure sempre em banco vazio e isolado, com credenciais distintas:

```bash
createdb prescripta_restore_test
pg_restore --exit-on-error --no-owner --no-acl --dbname=prescripta_restore_test prescripta.dump
alembic current
alembic check
```

O dump não leva usuários nem permissões. Antes de ligar a aplicação ao banco restaurado, rode
`python -m app.cli.database` com `PRESCRIPTA_RUNTIME_DATABASE_PASSWORD` definida: ele recria o usuário
`prescripta_app` e as permissões. Confira `row_security: active` em `/api/readiness`.

Uma cópia traz todas as organizações da instalação. Para levar os dados de uma só, use a
[exportação](organizations.md). Uma cópia antiga pode trazer de volta uma organização já apagada: repita a exclusão.

Execute smoke tests de autenticação, contagens, integridade de snapshot/hash e relatórios. Usuário da mesma
organização sem relação deve continuar sem paciente. Destrua o
ambiente de teste conforme a política de retenção. Um backup só é considerado válido após restauração
testada; mantenha evidência do exercício e tempo real de recuperação.

## SQLite local

Pare o processo antes de copiar o arquivo e use somente dados fictícios. Bancos `.db` são ignorados
pelo Git. Não promova uma cópia SQLite a ambiente não local.

## Falhas e escalonamento

Hash divergente, restauração parcial ou migration ausente é incidente: preserve logs minimizados,
isole o artefato, não sobrescreva o último backup conhecido e siga o
[plano de resposta](incident-response.md).

## Exercício automatizado

`scripts/postgres-backup-restore.sh` usa diretório temporário, dump custom, checksum antes do restore e
`--exit-on-error`. Depois compara a contagem de cada tabela e o texto de cada política de linha; qualquer diferença
reprova. `Qualification` migra da última versão estável até a atual, cria duas clínicas fictícias, restaura em base
vazia e publica apenas o JSON de evidência; dump e URLs nunca viram
artifact. Isso comprova o exercício do RC, não define RPO/RTO de uma instituição real.
