#!/usr/bin/env bash
# Homologação local com HTTPS e segredos próprios, com dados fictícios.
#   bash scripts/staging.sh up      sobe e mostra o convite da primeira organização
#   bash scripts/staging.sh backup  grava uma cópia cifrada em .staging/
#   bash scripts/staging.sh drill   ensaio à parte: sobe, usa, copia, apaga, restaura e confere
#   bash scripts/staging.sh down    desliga e guarda os dados
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077

# O ensaio apaga o banco: ele tem projeto, segredos e volume próprios.
if [ "${1:-}" = drill ]; then
  folder=.staging/drill project=prescripta-drill
  # Restos de um ensaio que parou no meio.
  docker compose --project-name "$project" down --volumes --remove-orphans 2> /dev/null
  rm -rf -- "$folder"
  # O ensaio usa a imagem leve, para provar que ela basta fora da pesquisa.
  export PRESCRIPTA_RESEARCH=false
else
  folder=.staging project=prescripta-staging
fi
export PRESCRIPTA_STAGING_DIR="$folder"
https_port="${PRESCRIPTA_HTTPS_PORT:-8443}"
# Fora do modo local a API recusa `localhost`. Para abrir no navegador, aponte este nome para
# 127.0.0.1 no arquivo de hosts da máquina.
host="${PRESCRIPTA_STAGING_HOST:-prescripta.test}"
url="https://$host:$https_port"
random() { openssl rand -hex 32; }

if [ ! -s "$folder/env" ]; then
  mkdir -p "$folder"
  {
    echo "PRESCRIPTA_SECRET_KEY=$(random)"
    echo "PRESCRIPTA_POSTGRES_PASSWORD=$(random)"
    echo "PRESCRIPTA_RUNTIME_DATABASE_PASSWORD=$(random)"
    echo "PRESCRIPTA_PLATFORM_INSTITUTION_ID=central"
  } > "$folder/env"
  random > "$folder/backup-passphrase"
  # Certificado só desta máquina. Fora daqui, use o de uma autoridade reconhecida.
  MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:2048 -nodes -days 90 -subj "/CN=$host" \
    -addext "subjectAltName=DNS:$host" \
    -keyout "$folder/tls.key" -out "$folder/tls.crt" 2> /dev/null
  # No Compose local os segredos são arquivos montados: os processos sem privilégio precisam lê-los.
  chmod 755 "$folder"
  chmod 644 "$folder/tls.key" "$folder/tls.crt" "$folder/backup-passphrase"
fi

export PRESCRIPTA_PUBLIC_URL="$url" PRESCRIPTA_HTTPS_PORT="$https_port"
compose=(docker compose --project-name "$project" --env-file "$folder/env" --file compose.yaml --file compose.staging.yaml)
owner='postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1/$POSTGRES_DB'
organization() { "${compose[@]}" run --rm --no-deps -T migrate python -m app.cli.organization "$@"; }
database() { "${compose[@]}" exec -T postgres bash -c "$1"; }
get() {
  curl --silent --show-error --cacert "$folder/tls.crt" --resolve "$host:$https_port:127.0.0.1" "$@"
}

up() {
  "${compose[@]}" build --quiet
  "${compose[@]}" up --detach --wait
}

backup() {
  # O nome final só aparece quando a cópia terminou bem.
  database "PRESCRIPTA_BACKUP_URL=$owner PRESCRIPTA_BACKUP_PASSPHRASE_FILE=/run/secrets/backup_passphrase \
    bash /ops/postgres-backup.sh" > "$1.part"
  mv "$1.part" "$1"
}

restore() {
  "${compose[@]}" stop proxy frontend backend
  database 'dropdb --force -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
  database "PRESCRIPTA_RESTORE_URL=$owner PRESCRIPTA_BACKUP_PASSPHRASE_FILE=/run/secrets/backup_passphrase \
    bash /ops/postgres-restore.sh" < "$1"
  # Recria o usuário comum e as permissões, e aplica o que faltar de migração.
  "${compose[@]}" up --detach --wait
}

expect() {
  if [ "$2" != "$3" ]; then
    echo "$1: esperava $2, veio $3" >&2
    exit 1
  fi
}

check_edge() {
  local headers
  headers="$(get --include "$url/api/ready")"
  grep -q '"ready"' <<< "$headers"
  grep -qi '^strict-transport-security:' <<< "$headers"
  expect "http na porta segura" 301 "$(get -o /dev/null -w '%{http_code}' "http://$host:$https_port/")"
  expect "TLS 1.1" 000 "$(get --tls-max 1.1 -o /dev/null -w '%{http_code}' "$url/" 2> /dev/null || true)"
  expect "medidas pela internet" 0 "$(get "$url/metrics" | grep -c prescripta_ready || true)"
  # A interface só pode falar com este endereço, e nenhuma outra porta fica publicada.
  get --head "$url/" | grep -qi "connect-src 'self' $url"
  expect "portas publicadas" "$https_port" \
    "$("${compose[@]}" ps --format '{{range .Publishers}}{{if .PublishedPort}}{{.PublishedPort}} {{end}}{{end}}' | xargs)"
}

drill() {
  trap '"${compose[@]}" logs --no-color --tail=60 >&2 || true' ERR
  up
  check_edge
  local token jar="$folder/cookies" password="Homologacao-$RANDOM-ficticia"
  token="$(organization create central --name "Central Ficticia" --admin-name "Ana Exemplo" \
    --admin-email ana@exemplo.example | sed -n 2p | tr -d '\r')"
  get --fail -o /dev/null -H 'Content-Type: application/json' \
    -d "{\"token\":\"$token\",\"password\":\"$password\"}" "$url/api/auth/invitations/accept"
  sign_in() {
    rm -f "$jar"
    get -o /dev/null -w '%{http_code}' -c "$jar" -H "Origin: $url" -H 'Content-Type: application/json' \
      -d "{\"email\":\"ana@exemplo.example\",\"password\":\"$password\"}" "$url/api/auth/login"
  }
  expect "entrada" 200 "$(sign_in)"
  # Cookie de sessão: só por HTTPS e fora do alcance de scripts.
  grep -F "#HttpOnly_$host" "$jar" | cut -f4 | sort -u | grep -qx TRUE

  local copy="$folder/drill.dump.gpg" started
  started="$(date +%s)"
  backup "$copy"
  local copied="$(($(date +%s) - started))"
  # O que entra depois da cópia se perde: é isso que o intervalo entre cópias decide.
  organization create depois --name "Depois da copia" --admin-name X --admin-email x@exemplo.example > /dev/null
  started="$(date +%s)"
  restore "$copy"
  local restored="$(($(date +%s) - started))"
  check_edge
  expect "entrada depois de restaurar" 200 "$(sign_in)"
  expect "organizações restauradas" central \
    "$(database 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atqc "SELECT id FROM institutions"' | tr -d '\r')"
  expect "isolamento por linha" active "$(get -b "$jar" "$url/api/readiness" | sed -n 's/.*"row_security":"\([a-z]*\)".*/\1/p')"

  if "${compose[@]}" exec -T backend python -c "import scipy" 2> /dev/null; then
    echo "A imagem leve trouxe a biblioteca estatística." >&2
    exit 1
  fi

  "${compose[@]}" down --volumes
  rm -rf -- "$folder"
  printf '{"schema":"staging-drill-v1","backup_seconds":%s,"restore_seconds":%s}\n' "$copied" "$restored"
}

case "${1:-}" in
  up)
    up
    echo "Pronto em $url ($host precisa apontar para 127.0.0.1). O navegador vai avisar que o certificado é só desta máquina."
    echo "Primeira organização: docker compose --env-file $folder/env -f compose.yaml -f compose.staging.yaml \\"
    echo "  run --rm migrate python -m app.cli.organization create central --name ... --admin-name ... --admin-email ..."
    ;;
  backup)
    copy="$folder/prescripta-$(date +%Y%m%d-%H%M%S).dump.gpg"
    backup "$copy"
    echo "$copy"
    ;;
  drill) drill ;;
  down) "${compose[@]}" down ;;
  *)
    sed -n '2,6p' "${BASH_SOURCE[0]}" >&2
    exit 2
    ;;
esac
