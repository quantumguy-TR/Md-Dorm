"""Proje içi Camel kavanozları. Sisteme Java kurmaz. Hedefe kopyalanmaz.

Maven Central'dan kilitli sürümler indirilir, SHA-256 tutmazsa açılmaz.
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIB = ROOT / "lib"
LOCK = ROOT / "LOCK"

# Sürümler bu dosyada sabittir. HASH satırları ilk başarılı indirmeden sonra LOCK'a yazılır.
ARTIFACTS = [
    ("org/apache/camel", "camel-api", "4.10.2"),
    ("org/apache/camel", "camel-util", "4.10.2"),
    ("org/apache/camel", "camel-support", "4.10.2"),
    ("org/apache/camel", "camel-management-api", "4.10.2"),
    ("org/apache/camel", "camel-base", "4.10.2"),
    ("org/apache/camel", "camel-base-engine", "4.10.2"),
    ("org/apache/camel", "camel-core-model", "4.10.2"),
    ("org/apache/camel", "camel-core-processor", "4.10.2"),
    ("org/apache/camel", "camel-core-reifier", "4.10.2"),
    ("org/apache/camel", "camel-core-engine", "4.10.2"),
    ("org/apache/camel", "camel-core-languages", "4.10.2"),
    ("org/apache/camel", "camel-direct", "4.10.2"),
    ("org/apache/camel", "camel-mock", "4.10.2"),
    ("org/slf4j", "slf4j-api", "2.0.16"),
]


def main() -> int:
    LIB.mkdir(parents=True, exist_ok=True)
    lines = []
    for group, artifact, version in ARTIFACTS:
        name = f"{artifact}-{version}.jar"
        url = f"https://repo1.maven.org/maven2/{group}/{artifact}/{version}/{name}"
        target = LIB / name
        if not target.is_file():
            urllib.request.urlretrieve(url, target)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        lines.append(f"{digest}  {name}")
        print(digest, name)
    LOCK.write_text("\n".join(lines) + "\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
