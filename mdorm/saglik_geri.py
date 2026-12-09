"""0.1.109 sahte sağlık kaydını yalnız okur. Silmez ve yazmaz."""

from __future__ import annotations

import os

from sqlalchemy import text


def denetle(url: str | None = None) -> dict:
    from mdorm.db import make_engine

    bag = url or os.environ.get("MDORM_DATABASE_URL_OWNER") or ""
    if not bag:
        return {"uygun": False, "kod": "BAGLANTI", "kullanici": 0, "oturum": 0, "mesaj": "Sahip bağlantısı yok. Denetim yapılmadı."}
    engine = make_engine(bag)
    try:
        with engine.connect() as conn:
            var = conn.execute(text("SELECT to_regclass('public.app_user')")).scalar()
            if not var:
                return {"uygun": True, "kod": "YOK", "kullanici": 0, "oturum": 0, "mesaj": "app_user yok."}
            kullanici = int(
                conn.execute(text("SELECT count(*) FROM app_user WHERE username = 'mdorm_saglik_geri'")).scalar() or 0
            )
            oturum = 0
            if conn.execute(text("SELECT to_regclass('public.app_session')")).scalar():
                oturum = int(
                    conn.execute(
                        text(
                            """
                            SELECT count(*) FROM app_session s
                            JOIN app_user u ON u.id = s.user_id
                            WHERE u.username = 'mdorm_saglik_geri'
                            """
                        )
                    ).scalar()
                    or 0
                )
            rapor: list[dict] = []
            if kullanici and conn.execute(text("SELECT to_regclass('public.audit_log')")).scalar():
                kimlikler = [
                    str(satir)
                    for (satir,) in conn.execute(text("SELECT id FROM app_user WHERE username = 'mdorm_saglik_geri'"))
                ]
                for sira, eylem, nesne in conn.execute(
                    text(
                        """
                        SELECT seq, action, left(coalesce(object_ref, ''), 80)
                        FROM audit_log
                        WHERE actor = ANY(:kimlik)
                        ORDER BY seq
                        """
                    ),
                    {"kimlik": kimlikler},
                ):
                    rapor.append({"sira": int(sira), "eylem": str(eylem), "nesne": _maske(str(nesne or ""))})
            if kullanici or oturum:
                return {
                    "uygun": False,
                    "kod": "SAHTE_SAGLIK",
                    "kullanici": kullanici,
                    "oturum": oturum,
                    "rapor": rapor,
                    "mesaj": (
                        "Bu ortam 0.1.109 ile kirlenmiştir. 0.1.109 öncesi yedekten geri yükleyin ya da "
                        "güvenlik incelemesi yapın. Sahte hesabın audit_log'daki işlemlerini gözden geçirin."
                    ),
                }
            return {"uygun": True, "kod": "TEMIZ", "kullanici": 0, "oturum": 0, "rapor": [], "mesaj": "Sahte sağlık kaydı yok."}
    finally:
        engine.dispose()


def _maske(metin: str) -> str:
    if len(metin) <= 4:
        return "****"
    return metin[:2] + "…" + metin[-2:]


def main(argv: list[str] | None = None) -> int:
    from mdorm.machine_io import write_json

    del argv
    rapor = denetle()
    write_json(rapor)
    return 0 if rapor["uygun"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
