"""EDB taşınabilir PostgreSQL 16 arşivi.

Özet, get.enterprisedb.com üzerindeki resmi .sha256 dosyasından alındı.
Betik bu sabitten farklı bir özeti sessizce kabul etmez.
"""

import sys

EDB_PG16_ZIP_NAME = "postgresql-16.15-5-windows-x64-binaries.zip"
EDB_PG16_URL = "https://get.enterprisedb.com/postgresql/" + EDB_PG16_ZIP_NAME
EDB_PG16_SHA256_URL = EDB_PG16_URL + ".sha256"
EDB_PG16_SHA256 = "43bb45f173a6f08cf1d29a97a6d8deb119e8e8093a24c00d2d1001a0ccaa8281"


def sha256_matches(actual: str) -> bool:
    return actual.strip().lower() == EDB_PG16_SHA256


def main() -> int:
    # Üç satır ASCII. Yol dizesi içine gömülmez.
    sys.stdout.buffer.write(
        f"{EDB_PG16_SHA256}\n{EDB_PG16_URL}\n{EDB_PG16_SHA256_URL}\n".encode("ascii")
    )
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
