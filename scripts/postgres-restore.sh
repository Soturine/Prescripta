#!/usr/bin/env bash
# Restaura a cópia cifrada lida da entrada padrão em um banco vazio.
#   PRESCRIPTA_RESTORE_URL=postgresql://... PRESCRIPTA_BACKUP_PASSPHRASE_FILE=/caminho \
#     bash scripts/postgres-restore.sh < prescripta.dump.gpg
# Depois, rode `python -m app.cli.database`: a cópia não leva usuários nem permissões do banco.
set -euo pipefail

: "${PRESCRIPTA_RESTORE_URL:?endereço do banco vazio}"
: "${PRESCRIPTA_BACKUP_PASSPHRASE_FILE:?arquivo com a senha da cópia}"

work_dir="$(mktemp -d)"
trap 'rm -rf -- "$work_dir"' EXIT
export GNUPGHOME="$work_dir"
cat > "$work_dir/copy.gpg"

open_copy() {
  gpg --batch --quiet --decrypt --pinentry-mode loopback \
    --passphrase-file "$PRESCRIPTA_BACKUP_PASSPHRASE_FILE" "$work_dir/copy.gpg"
}

tables="$(psql "$PRESCRIPTA_RESTORE_URL" -v ON_ERROR_STOP=1 -Atqc \
  "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")"
if [ "$tables" != 0 ]; then
  echo "O banco de destino já tem tabelas. Restaure em um banco vazio." >&2
  exit 1
fi
# A cifra só acusa alteração no fim da leitura: uma passada inteira antes de gravar qualquer linha.
if ! open_copy > /dev/null; then
  echo "Senha errada ou cópia alterada. Nada foi restaurado." >&2
  exit 1
fi
open_copy | pg_restore --single-transaction --exit-on-error --no-owner --no-acl \
  --dbname="$PRESCRIPTA_RESTORE_URL"
