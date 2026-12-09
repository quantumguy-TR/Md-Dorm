"""0.1.131 kurulum kökü sır adresini ortama yazmaz."""

from __future__ import annotations

import os
import subprocess
import sys

from tests.e2e.kurulum import kurulum_koku, temiz_ortam


def test_kurulum_sifreyi_ortama_yazmaz(app, tmp_path):
    from mdorm.cli import _baglanti_adi, _kurulum_ortam
    from mdorm.config import get_settings, komut_bilet, komut_database_url, komut_database_url_owner, komut_gizli_sil

    kok = kurulum_koku(tmp_path)
    eski_uygulama = os.environ.pop("MDORM_DATABASE_URL")
    eski_sahip = os.environ.pop("MDORM_DATABASE_URL_OWNER")
    eski_bilet = os.environ.pop("MDORM_KARAR_BILET", None)
    get_settings.cache_clear()
    try:
        hata = _kurulum_ortam(str(kok))
        assert hata is None
        assert "MDORM_DATABASE_URL" not in os.environ
        assert "MDORM_DATABASE_URL_OWNER" not in os.environ
        assert "MDORM_KARAR_BILET" not in os.environ
        uygulama, uygulama_hata = _baglanti_adi(komut_database_url())
        sahip, sahip_hata = _baglanti_adi(komut_database_url_owner())
        assert uygulama_hata is None and sahip_hata is None
        assert uygulama == sahip == "mdorm_test"
        assert komut_bilet()
    finally:
        os.environ["MDORM_DATABASE_URL"] = eski_uygulama
        os.environ["MDORM_DATABASE_URL_OWNER"] = eski_sahip
        if eski_bilet is not None:
            os.environ["MDORM_KARAR_BILET"] = eski_bilet
        komut_gizli_sil()
        get_settings.cache_clear()


def test_kurulum_eksik_dosya_cwd_ye_dusmez(app, tmp_path):
    kok = kurulum_koku(tmp_path)
    bos = tmp_path / "bos"
    bos.mkdir()
    env = temiz_ortam()
    proc = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle", "--kuru", "--kurulum", str(bos)],
        cwd=kok,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 3
    assert "secrets/mdorm-dev.env yok" in proc.stdout
    assert "postgresql" not in proc.stdout.lower()
    yarim = tmp_path / "yarim"
    (yarim / "secrets").mkdir(parents=True)
    (yarim / "secrets" / "mdorm-dev.env").write_text("MDORM_ENV=DEV\nMDORM_PORT=8742\n", encoding="utf-8")
    eksik = subprocess.run(
        [sys.executable, "-m", "mdorm", "sentetik", "yukle", "--kuru", "--kurulum", str(yarim)],
        cwd=kok,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert eksik.returncode == 3
    assert "sir/karar.bilet yok" in eksik.stdout
