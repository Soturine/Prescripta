#!/usr/bin/env bash
set -Eeuo pipefail

compose=(docker compose --project-name prescripta-smoke)
backend_port="${PRESCRIPTA_BACKEND_PORT:-8000}"
frontend_port="${PRESCRIPTA_FRONTEND_PORT:-8080}"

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

curl --fail --silent --show-error http://127.0.0.1:${backend_port}/health >/dev/null
curl --fail --silent --show-error http://127.0.0.1:${frontend_port}/healthz >/dev/null
curl --fail --silent --show-error http://127.0.0.1:${frontend_port}/ >/dev/null

curl --fail --silent --show-error http://127.0.0.1:${backend_port}/ready >/dev/null

# Todo arquivo local citado pelo index precisa existir na imagem, e a CSP e o CORS precisam
# corresponder às portas publicadas.
curl --fail --silent http://127.0.0.1:${frontend_port}/ | grep -oE '(src|href)="/[^"]+"' | cut -d'"' -f2 |
  while read -r asset; do
    curl --fail --silent --show-error --output /dev/null "http://127.0.0.1:${frontend_port}${asset}"
  done
curl --fail --silent --head http://127.0.0.1:${frontend_port}/ | grep -qi "connect-src 'self' .*:${backend_port}"
# Cada arquivo leva os cabeçalhos de segurança, e só o que tem resumo no nome fica guardado para sempre.
script=$(curl --fail --silent http://127.0.0.1:${frontend_port}/ | grep -oE '/assets/[^"]+\.js' | head -1)
for expected in "${script}|immutable" "/sw.js|no-cache" "/|no-cache" "/portal/demo/app.webmanifest|manifest+json"; do
  headers=$(curl --fail --silent --head "http://127.0.0.1:${frontend_port}${expected%%|*}")
  grep -qi "x-content-type-options: nosniff" <<<"$headers"
  grep -qi "content-security-policy" <<<"$headers"
  grep -qF "${expected##*|}" <<<"$headers"
done
curl --fail --silent --include --header "Origin: http://localhost:${frontend_port}" \
  http://127.0.0.1:${backend_port}/api/health |
  grep -qi "access-control-allow-origin: http://localhost:${frontend_port}"

test "$("${compose[@]}" exec -T backend id -u)" != "0"
test "$("${compose[@]}" exec -T frontend id -u)" != "0"
# Mitigação da CVE-2026-146838: os conversores vulneráveis da glibc não podem estar disponíveis.
"${compose[@]}" exec -T backend python -c "
import ctypes
libc = ctypes.CDLL(None)
libc.iconv_open.restype = ctypes.c_long
assert libc.iconv_open(b'UTF-8', b'CP1255') == libc.iconv_open(b'UTF-8', b'CP1258') == -1
"

# Leitura de imagem na própria imagem publicada: sem gravar em disco, com os limites de memória e
# sem privilégio. A página é um texto desenhado e transformado em figura.
"${compose[@]}" exec -T backend python -c "
import io
import pypdfium2 as pdfium
from app.reports.pdf_renderer import SimplePDFRenderer
from app.services import scanned_pages
source = pdfium.PdfDocument(SimplePDFRenderer().render(['Nega alergia a penicilina']))
scanned = pdfium.PdfDocument.new()
picture = pdfium.PdfImage.new(scanned)
picture.set_bitmap(source[0].render(scale=200 / 72))
picture.set_matrix(pdfium.PdfMatrix().scale(595, 842))
page = scanned.new_page(595, 842)
page.insert_obj(picture)
page.gen_content()
output = io.BytesIO()
scanned.save(output)
found = scanned_pages.read(output.getvalue(), [1])[1]
assert found.status == 'read_from_image' and 'penicilina' in found.text, found
"

"${compose[@]}" run --rm migrate
"${compose[@]}" restart backend
"${compose[@]}" up --detach --wait backend frontend
curl --fail --silent --show-error http://127.0.0.1:${backend_port}/health >/dev/null

# Depois do reinício o catálogo continua legível, e a aplicação segue sujeita às políticas de linha.
"${compose[@]}" exec -T backend python -c "
import json
from urllib.request import Request, urlopen
from app.database.seed import DEMO_USERS
from app.database.session import engine
from app.database.tenancy import bypasses_row_security
email, password = next(item[1:3] for item in DEMO_USERS if item[1].startswith('medico@'))
body = json.dumps({'email': email, 'password': password}).encode()
api = 'http://127.0.0.1:8000/api'
login = urlopen(Request(f'{api}/auth/login', body, {'Content-Type': 'application/json'}))
bearer = {'Authorization': 'Bearer ' + json.load(login)['access_token']}
assert json.load(urlopen(Request(f'{api}/medications', headers=bearer)))
assert json.load(urlopen(Request(f'{api}/patients', headers=bearer)))
with engine.connect() as connection:
    assert bypasses_row_security(connection) is False
"

# Banco fora: o processo continua vivo, mas deixa de aceitar tráfego; ao voltar, se recupera.
"${compose[@]}" stop postgres
curl --fail --silent --show-error http://127.0.0.1:${backend_port}/health >/dev/null
test "$(curl --silent --max-time 20 --output /dev/null --write-out '%{http_code}' http://127.0.0.1:${backend_port}/ready)" = "503"
"${compose[@]}" up --detach --wait postgres
curl --fail --silent --show-error --retry 10 --retry-delay 2 --retry-all-errors http://127.0.0.1:${backend_port}/ready >/dev/null

echo "Container smoke OK: build, migration, readiness, database outage, restart, scanned page and non-root verified."
