#!/usr/bin/env bash
# MDORM kurulum ön kontrolü ve isteğe bağlı DEV kurulumu.
# Paylaşılan PATH, güvenlik duvarı, başka veritabanı, başka hizmet ve vekil değişmez.
# Canlı kurulum bu betikle yapılmaz. --env DEV zorunludur.
set -euo pipefail

ENV_NAME=""
PORT=""
ROOT_DIR=""
APPLY=0
PREFLIGHT_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env) ENV_NAME="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --root) ROOT_DIR="$2"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    --preflight-only) PREFLIGHT_ONLY=1; shift ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 2 ;;
  esac
done

if [[ "$ENV_NAME" != "DEV" ]]; then
  echo "Kurulum reddedildi. --env DEV açıkça verilmelidir. TEST, UAT ve PROD bu betikle açılmaz." >&2
  exit 2
fi
if [[ -z "$PORT" || -z "$ROOT_DIR" ]]; then
  echo "--port ve --root zorunludur. Boş port varsayılmaz." >&2
  exit 2
fi
if [[ "$PORT" == "8800" || "$PORT" == "8000" ]]; then
  echo "Port $PORT kullanılamaz. 8800 Nexus, 8000 hedefteki mevcut dinleyicidir." >&2
  exit 2
fi
case "$ROOT_DIR" in
  /|/usr|/usr/*|/etc|/etc/*|/var/lib/postgresql|/var/lib/postgresql/*) echo "Kök yasak: $ROOT_DIR" >&2; exit 2 ;;
esac

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
PYTHON=${PYTHON:-python3}
export PYTHONPATH="${PYTHONPATH:-$REPO_ROOT}"
"$PYTHON" -c "import json,sys; from mdorm.preflight import preflight; json.dump(preflight(int(sys.argv[1]), [sys.argv[2]]), sys.stdout, ensure_ascii=False, indent=2)" "$PORT" "$ROOT_DIR" | tee "${TMPDIR:-/tmp}/mdorm-preflight.json"
if ! "$PYTHON" - <<PY
import json, pathlib, sys
report = json.loads(pathlib.Path("${TMPDIR:-/tmp}/mdorm-preflight.json").read_text())
sys.exit(0 if report.get("uygun") else 1)
PY
then
  echo "Ön kontrol uygun değil. Kurulum durdu." >&2
  exit 3
fi
if [[ "$PREFLIGHT_ONLY" == "1" || "$APPLY" != "1" ]]; then
  echo "Ön kontrol bitti. Dosya kopyalanmadı, hizmet açılmadı. Uygulamak için --apply ekleyin."
  exit 0
fi
if [[ -e "$ROOT_DIR" && -n "$(ls -A "$ROOT_DIR" 2>/dev/null || true)" ]]; then
  echo "Hedef dolu: $ROOT_DIR. Üzerine yazılmadı." >&2
  exit 4
fi
mkdir -p "$ROOT_DIR"
python3 -m venv "$ROOT_DIR/.venv"
"$ROOT_DIR/.venv/bin/pip" install -r "$REPO_ROOT/requirements.lock"
cp -a "$REPO_ROOT/mdorm" "$REPO_ROOT/alembic" "$REPO_ROOT/alembic.ini" "$REPO_ROOT/deploy" "$ROOT_DIR/"
cat > "$ROOT_DIR/install-manifest.json" <<EOF
{"urun":"mdorm","ortam":"DEV","kok":"$ROOT_DIR","port":$PORT,"veritabani":[],"hizmet":null}
EOF
echo "DEV dosyaları $ROOT_DIR altına alındı. Veritabanı, hizmet ve güvenlik duvarı değişmedi."
