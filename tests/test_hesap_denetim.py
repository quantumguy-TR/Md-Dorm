"""Hesap açma denetim izi ve ilk yönetici komutunun sınırı (11 Aralık 2026 sunucu bulguları)."""
from sqlalchemy import text


def _hesap_izleri(engine):
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text("SELECT username, hedef, ip FROM login_audit WHERE action = 'HESAP' ORDER BY at"))]


def test_ilk_yonetici_denetim_izine_duser(client, migrated, tmp_path):
    from mdorm.cli import _ilk_yonetici

    assert _ilk_yonetici("ilk.iz", str(tmp_path / "ilk.txt")) == 0
    assert _hesap_izleri(migrated) == [("yerel-komut", "ilk.iz", "yerel")]


def test_yonetici_varken_ilk_yonetici_reddedilir(client, migrated, tmp_path, capsys):
    from mdorm.cli import _ilk_yonetici

    assert _ilk_yonetici("ilk.bir", str(tmp_path / "bir.txt")) == 0
    capsys.readouterr()
    hedef = tmp_path / "iki.txt"
    assert _ilk_yonetici("ilk.iki", str(hedef)) == 2
    cikti = capsys.readouterr().out
    assert "yazilmadi" in cikti and "kurtarma" in cikti
    assert not hedef.exists()
    with migrated.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM app_user WHERE username = 'ilk.iki'")).scalar() == 0
    assert len(_hesap_izleri(migrated)) == 1


def test_kurtarma_ile_acilir_ve_ayri_izlenir(client, migrated, tmp_path):
    from mdorm.cli import _ilk_yonetici

    assert _ilk_yonetici("ilk.bir", str(tmp_path / "bir.txt")) == 0
    assert _ilk_yonetici("ilk.iki", str(tmp_path / "iki.txt"), kurtarma=True) == 0
    assert _hesap_izleri(migrated)[-1] == ("yerel-komut-kurtarma", "ilk.iki", "yerel")


def test_pasif_yonetici_engel_degildir(client, migrated, tmp_path):
    from mdorm.cli import _ilk_yonetici

    assert _ilk_yonetici("ilk.bir", str(tmp_path / "bir.txt")) == 0
    with migrated.begin() as conn:
        conn.execute(text("UPDATE app_user SET active = false WHERE username = 'ilk.bir'"))
    assert _ilk_yonetici("ilk.iki", str(tmp_path / "iki.txt")) == 0


def test_kullanici_ekle_denetim_izine_duser(client, migrated, tmp_path):
    from mdorm.cli import _ilk_yonetici, _kullanici_ekle

    assert _ilk_yonetici("ilk.bir", str(tmp_path / "bir.txt")) == 0
    assert _kullanici_ekle("okur.iz", "is_okuma", "tum", "tum", str(tmp_path / "okur.txt")) == 0
    assert ("yerel-komut", "okur.iz", "yerel") in _hesap_izleri(migrated)
