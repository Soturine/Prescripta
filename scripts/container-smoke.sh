#!/usr/bin/env bash
set -Eeuo pipefail

compose=(docker compose --project-name prescripta-smoke)

cleanup() {
  status=$?
  if [[ $status -ne 0 ]]; then
    "${compose[@]}" logs --no-color --tail=120 || true
  fi
  if [[ "${PRESCRIPTA_KEEP_CONTAINERS:-false}" != "true" ]]; then
    "${compose[@]}" down --volumes --remove-orphans || true
  fi
  exit "$status"
}
trap cleanup EXIT

"${compose[@]}" config --quiet
"${compose[@]}" build backend frontend migrate
"${compose[@]}" up --detach --wait

curl --fail --silent --show-error http://127.0.0.1:8000/health >/dev/null
curl --fail --silent --show-error http://127.0.0.1:8080/healthz >/dev/null
curl --fail --silent --show-error http://127.0.0.1:8080/ >/dev/null

curl --fail --silent --show-error http://127.0.0.1:8000/ready >/dev/null

test "$("${compose[@]}" exec -T backend id -u)" != "0"
test "$("${compose[@]}" exec -T frontend id -u)" != "0"

"${compose[@]}" run --rm migrate
"${compose[@]}" restart backend
"${compose[@]}" up --detach --wait backend frontend
curl --fail --silent --show-error http://127.0.0.1:8000/health >/dev/null

# Banco fora: o processo continua vivo, mas deixa de aceitar tráfego; ao voltar, se recupera.
"${compose[@]}" stop postgres
curl --fail --silent --show-error http://127.0.0.1:8000/health >/dev/null
test "$(curl --silent --max-time 20 --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8000/ready)" = "503"
"${compose[@]}" up --detach --wait postgres
curl --fail --silent --show-error --retry 10 --retry-delay 2 --retry-all-errors http://127.0.0.1:8000/ready >/dev/null

echo "Container smoke OK: build, migration, readiness, database outage, restart and non-root verified."
