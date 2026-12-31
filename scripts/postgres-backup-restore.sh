#!/usr/bin/env bash
set -euo pipefail

: "${PRESCRIPTA_BACKUP_SOURCE_URL:?source URL required}"
: "${PRESCRIPTA_RESTORE_TARGET_URL:?restore target URL required}"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work_dir="$(mktemp -d)"
trap 'rm -rf -- "$work_dir"' EXIT
copy="$work_dir/prescripta.dump.gpg"
# Senha só deste exercício. Os dois comandos são os mesmos de uma cópia de verdade.
export PRESCRIPTA_BACKUP_PASSPHRASE_FILE="$work_dir/passphrase"
head -c 32 /dev/urandom | base64 > "$PRESCRIPTA_BACKUP_PASSPHRASE_FILE"
export PRESCRIPTA_BACKUP_URL="$PRESCRIPTA_BACKUP_SOURCE_URL"
export PRESCRIPTA_RESTORE_URL="$PRESCRIPTA_RESTORE_TARGET_URL"

started="$(date +%s)"
bash "$here/postgres-backup.sh" > "$copy"
if grep -aq "PGDMP" "$copy"; then
  echo "A cópia saiu sem cifra." >&2
  exit 1
fi

# Uma cópia alterada e uma senha errada precisam ser recusadas antes de gravar qualquer linha.
must_refuse() {
  if "$@" 2> /dev/null; then
    echo "Uma cópia inválida foi aceita." >&2
    exit 1
  fi
}
middle="$(( $(stat -c %s "$copy") / 2 ))"
{ head -c "$middle" "$copy"; printf 'alterado'; tail -c +"$((middle + 9))" "$copy"; } > "$work_dir/changed"
must_refuse bash "$here/postgres-restore.sh" < "$work_dir/changed"
echo outra > "$work_dir/wrong"
PRESCRIPTA_BACKUP_PASSPHRASE_FILE="$work_dir/wrong" must_refuse bash "$here/postgres-restore.sh" < "$copy"

bash "$here/postgres-restore.sh" < "$copy"

# Contagem de cada tabela e texto de cada política: uma cópia sem as políticas teria os dados e
# nenhum isolamento entre organizações.
rows_query="SELECT table_name, (xpath('/row/c/text()', query_to_xml(
    format('SELECT count(*) AS c FROM public.%I', table_name), false, true, '')))[1]::text
  FROM information_schema.tables
  WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1"
policies_query="SELECT c.relname, c.relrowsecurity, p.policyname, p.permissive, p.roles, p.cmd, p.qual, p.with_check
  FROM pg_class c JOIN pg_policies p ON p.tablename = c.relname AND p.schemaname = 'public'
  WHERE c.relnamespace = 'public'::regnamespace ORDER BY 1, 3"

compare() {
  psql "$PRESCRIPTA_BACKUP_SOURCE_URL" -v ON_ERROR_STOP=1 -Atqc "$2" > "$work_dir/$1.source"
  psql "$PRESCRIPTA_RESTORE_TARGET_URL" -v ON_ERROR_STOP=1 -Atqc "$2" > "$work_dir/$1.restored"
  if ! diff "$work_dir/$1.source" "$work_dir/$1.restored" >&2; then
    echo "A cópia restaurada difere da origem em: $1" >&2
    exit 1
  fi
  if ! test -s "$work_dir/$1.source"; then
    echo "Nada para comparar em: $1" >&2
    exit 1
  fi
}
compare rows "$rows_query"
compare policies "$policies_query"

elapsed="$(( $(date +%s) - started ))"
printf '{"schema":"postgres-recovery-v3","tables":%s,"rows":%s,"policies":%s,"elapsed_seconds":%s,"encrypted":true,"altered_copy_refused":true}\n' \
  "$(wc -l < "$work_dir/rows.source")" \
  "$(awk -F'|' '{ total += $2 } END { print total }' "$work_dir/rows.source")" \
  "$(grep -c '|' "$work_dir/policies.source")" \
  "$elapsed"
