#!/usr/bin/env bash
# Cópia cifrada na saída padrão. Nada aberto toca o disco.
#   PRESCRIPTA_BACKUP_URL=postgresql://... PRESCRIPTA_BACKUP_PASSPHRASE_FILE=/caminho \
#     bash scripts/postgres-backup.sh > prescripta.dump.gpg
# Só guarde o arquivo se o comando terminar com 0: uma cópia cortada também decifra.
set -euo pipefail

: "${PRESCRIPTA_BACKUP_URL:?endereço do banco}"
: "${PRESCRIPTA_BACKUP_PASSPHRASE_FILE:?arquivo com a senha da cópia}"
test -s "$PRESCRIPTA_BACKUP_PASSPHRASE_FILE"

GNUPGHOME="$(mktemp -d)"
export GNUPGHOME
trap 'rm -rf -- "$GNUPGHOME"' EXIT

pg_dump --format=custom --no-owner --no-acl "$PRESCRIPTA_BACKUP_URL" |
  gpg --batch --quiet --symmetric --cipher-algo AES256 --compress-algo none \
    --pinentry-mode loopback --passphrase-file "$PRESCRIPTA_BACKUP_PASSPHRASE_FILE"
