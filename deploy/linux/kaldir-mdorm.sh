#!/usr/bin/env bash
# Yalnız manifestte yazılı MDORM kökünü kaldırır. Başka yazılım durdurulmaz.
set -euo pipefail
ROOT_DIR=""
DROP_OWN_DATABASE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --root) ROOT_DIR="$2"; shift 2 ;;
    --drop-own-database) DROP_OWN_DATABASE=1; shift ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$ROOT_DIR" || ! -f "$ROOT_DIR/install-manifest.json" ]]; then
  echo "Manifest yok. Silme yapılmadı." >&2
  exit 2
fi
python3 - <<PY
import json, pathlib, sys
root = pathlib.Path("$ROOT_DIR").resolve()
manifest = json.loads((root / "install-manifest.json").read_text())
if pathlib.Path(manifest["kok"]).resolve() != root:
    sys.exit("Manifest kökü uyuşmuyor")
if manifest.get("urun") != "mdorm" or manifest.get("ortam") != "DEV":
    sys.exit("Bu manifest MDORM DEV değil")
banned = {pathlib.Path(p) for p in ["/", "/usr", "/etc", "/var", "/opt"]}
if root in banned or not str(root).startswith("/"):
    sys.exit("Kök güvenli değil")
print("kaldirilabilir", root)
PY
rm -rf "$ROOT_DIR"
if [[ "$DROP_OWN_DATABASE" == "1" ]]; then
  echo "Veritabanı silme bu betikte otomatik değildir. Ayrı sahip komutu ve mdorm_ öneki kontrolü gerekir." >&2
fi
echo "Yalnız $ROOT_DIR kaldırıldı."
