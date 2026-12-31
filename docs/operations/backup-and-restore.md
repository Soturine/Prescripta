# Backup e restauração

## Escopo

PostgreSQL é o alvo fora do modo local. SQLite serve somente à demo. Defina RPO/RTO, retenção,
região, criptografia, responsável e base legal antes de armazenar dados reais.

## Copiar

Use um usuário de banco só para isto e guarde a senha da cópia em um cofre, longe da própria cópia. Quem perde a senha
perde a cópia.

```bash
export PRESCRIPTA_BACKUP_URL=postgresql://...            # nunca grave no log
export PRESCRIPTA_BACKUP_PASSPHRASE_FILE=/caminho/senha
bash scripts/postgres-backup.sh > prescripta.dump.gpg.parcial \
  && mv prescripta.dump.gpg.parcial "prescripta-$(date +%Y%m%d).dump.gpg"
```

O conteúdo é cifrado com AES-256 pelo GnuPG antes de tocar o disco. O nome final só aparece quando o comando termina bem,
porque uma cópia cortada também abre. Leve o arquivo para outro lugar, defina quando ele vence e não o coloque no Git nem em
artefato público de CI.

## Restaurar

Sempre em banco vazio. O comando recusa banco com tabelas, senha errada e arquivo alterado antes de gravar qualquer linha:

```bash
createdb prescripta_restore_test
PRESCRIPTA_RESTORE_URL=postgresql://.../prescripta_restore_test \
  bash scripts/postgres-restore.sh < prescripta-20261231.dump.gpg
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

Arquivo recusado, restauração parcial ou migration ausente é incidente: preserve logs minimizados,
isole o artefato, não sobrescreva o último backup conhecido e siga o
[plano de resposta](incident-response.md).

## Exercícios

- `scripts/postgres-backup-restore.sh` copia, tenta restaurar um arquivo alterado e um com senha errada, restaura o certo e
  compara a contagem de cada tabela e o texto de cada política de linha. Qualquer diferença reprova.
- `scripts/staging.sh drill` faz o caminho inteiro com a aplicação no ar. Veja [formas de instalar](deployment.md).

Os dois rodam na `Qualification` de cada versão, com duas clínicas fictícias. Só o resultado em JSON é publicado. Isso prova o
procedimento, não define o tempo de recuperação de uma instituição real.
