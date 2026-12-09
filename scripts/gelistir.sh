#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f var/dev.env ]]; then
  echo "var/dev.env yok. Parola dosyası depoya konmaz." >&2
  exit 2
fi
set -a
# kabuk sır sızdırmaz; dosya 600 olmalıdır
source var/dev.env
set +a
unset MDORM_DATABASE_URL_OWNER
export MDORM_EAGER_APP=0
python -m mdorm.cli preflight --port "$MDORM_PORT" --path "$(pwd)"
python -m mdorm.cli serve
