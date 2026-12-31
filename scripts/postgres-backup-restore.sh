#!/usr/bin/env bash
set -euo pipefail

: "${PRESCRIPTA_BACKUP_SOURCE_URL:?source URL required}"
: "${PRESCRIPTA_RESTORE_TARGET_URL:?restore target URL required}"

work_dir="$(mktemp -d)"
trap 'rm -rf -- "$work_dir"' EXIT
dump_file="$work_dir/prescripta.dump"

started="$(date +%s)"
pg_dump --format=custom --no-owner --no-acl \
  --file="$dump_file" "$PRESCRIPTA_BACKUP_SOURCE_URL"
sha256sum "$dump_file" > "$dump_file.sha256"
sha256sum -c "$dump_file.sha256" > /dev/null
pg_restore --exit-on-error --no-owner --no-acl \
  --dbname="$PRESCRIPTA_RESTORE_TARGET_URL" "$dump_file"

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
printf '{"schema":"postgres-recovery-v2","tables":%s,"rows":%s,"policies":%s,"elapsed_seconds":%s,"checksum_verified":true}\n' \
  "$(wc -l < "$work_dir/rows.source")" \
  "$(awk -F'|' '{ total += $2 } END { print total }' "$work_dir/rows.source")" \
  "$(grep -c '|' "$work_dir/policies.source")" \
  "$elapsed"
