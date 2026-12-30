#!/usr/bin/env bash
# Atalho para scripts/prescripta.py. Exemplo: scripts/prescripta.sh setup
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
for candidate in python3.14 python3.13 python3.12 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
    "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1; then
    exec "$candidate" "$root/scripts/prescripta.py" "$@"
  fi
done
echo "Python 3.12 ou mais novo não encontrado. Instale-o ou use Docker: docker compose up --build" >&2
exit 1
