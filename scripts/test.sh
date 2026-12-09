#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
source var/dev.env
set +a
exec .venv/bin/pytest tests
