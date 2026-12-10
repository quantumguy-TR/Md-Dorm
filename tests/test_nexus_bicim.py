"""Nexus biçim 1.0. Yalnız sentetik değer. Ham kimlik veritabanına girmez."""

from __future__ import annotations

import hashlib
import json
import time

from mdorm.errors import MdormError
from mdorm.nexus_bicim import ATAMASIZ, NEDEN, bicim, dosya_adlari, esleme
from mdorm.nexus_maske import aday_anahtar_mi, belirtec, gorunen
from mdorm.nexus_oku import _v2_yaz
from mdorm.validators import sentetik_iban_tr, sentetik_tckn, sentetik_vkn
from tests.nexus_bicim_uretici import uret
from tests.test_b135 import _dokum, _yok
from tests.test_nexus_135 import _anahtar, _komut


def _esleme_yaz(kok, govde: dict | None = None):
    yol = kok / "esleme.json"
    yol.write_text(json.dumps(govde or esleme(), ensure_ascii=False), encoding="utf-8")
    return yol


def test_bicim_elli_dokuz_dosya():
    adlar = dosya_adlari()
    assert len(adlar) == 59
    assert len(bicim()["dosyalar"]) == 59
    assert ATAMASIZ == {"satis_elemani"}
    for alan in ATAMASIZ:
        tanim = esleme()["dosyalar"][f"{alan}_aday.csv"]
        assert tanim["model"] == "yoksay"
    assert esleme()["dosyalar"]["envanter.csv"]["model"] == "yoksay"
    for alan in ("hizmet", "hesap_plani", "doviz", "odeme_plani", "proje"):
        assert esleme()["dosyalar"][f"{alan}_aday.csv"]["model"] == "aday"
        assert esleme()["dosyalar"][f"{alan}_kayit.csv"]["model"] == "kayit"


def test_bes_dosya_turu_ara_tabloya_yazilir_envanter_yazilmaz(client, tmp_path):
    """09.12.2026 kararı: beş tür yazılır; satis_elemani ve envanter yazılmaz."""
    kok = __import__("tests.e2e.kurulum", fromlist=["kurulum_koku"]).kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    uret(paket)
    yuk = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(_esleme_yaz(kok)), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    dokum = _dokum()
    for alan in ("hizmet", "hesap_plani", "doviz", "odeme_plani", "proje"):
        assert f"\t{alan}_aday\t" in dokum, alan
    assert "\tsatis_elemani_aday\t" not in dokum
    assert "\tenvanter\t" not in dokum


def test_kalite_sorunu_ayri_durumla_yazilir(client, tmp_path):
    """09.12.2026 kararı: kalite sorunu doğrulanmamış aday gibi değil, kalite sorunu olarak tutulur."""
    kok = __import__("tests.e2e.kurulum", fromlist=["kurulum_koku"]).kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    uret(paket)
    assert esleme()["dosyalar"]["party_kalite_sorunlari.csv"]["model"] == "kalite"
    yuk = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(_esleme_yaz(kok)), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    satirlar = [sat.split("\t") for sat in _dokum().splitlines() if "\tparty_kalite_sorunlari\t" in sat]
    assert satirlar
    for sat in satirlar:
        assert sat[3] == "kalite_sorunu", sat
        assert sat[7] != "\\N", "kalite sorunu adayına bağlanmalı"


def _surumlu_paket(hedef, surum):
    uret(hedef)
    ozet = json.loads((hedef / "paket.json").read_text(encoding="utf-8"))
    if surum is None:
        ozet.pop("anahtar_surumu", None)
    else:
        ozet["anahtar_surumu"] = surum
    (hedef / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    return hedef


def test_anahtar_surumu_partiye_yazilir_ve_karismaz(client, tmp_path):
    """Farklı anahtar sürümlü paketler aynı kayıt kümesi sayılmaz; eskisi geri alınmadan yenisi yazılmaz."""
    kok = __import__("tests.e2e.kurulum", fromlist=["kurulum_koku"]).kurulum_koku(tmp_path)
    _anahtar(kok)
    esleme_yol = _esleme_yaz(kok)
    ilk = _komut(kok, "yukle", "--kaynak", str(_surumlu_paket(tmp_path / "p1", 1)), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert ilk.returncode == 0, ilk.stdout + ilk.stderr
    assert "anahtar_surumu\t1\n" in ilk.stdout
    parti = next(sat.split("\t")[1] for sat in ilk.stdout.splitlines() if sat.startswith("parti\t"))
    ayni = _komut(kok, "yukle", "--kaynak", str(_surumlu_paket(tmp_path / "p2", "1")), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert ayni.returncode == 0, ayni.stdout + ayni.stderr
    parti2 = next(sat.split("\t")[1] for sat in ayni.stdout.splitlines() if sat.startswith("parti\t"))
    kuru = _komut(kok, "yukle", "--kaynak", str(_surumlu_paket(tmp_path / "p3", 2)), "--esleme", str(esleme_yol), "--kurulum", str(kok), "--kuru")
    assert "uyari\tanahtar_surumu_farkli\t1" in kuru.stdout, kuru.stdout + kuru.stderr
    farkli = _komut(kok, "yukle", "--kaynak", str(tmp_path / "p3"), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert farkli.returncode != 0
    assert "farklı anahtar sürümüyle" in farkli.stdout + farkli.stderr
    eski = _komut(kok, "yukle", "--kaynak", str(_surumlu_paket(tmp_path / "p4", None)), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert eski.returncode != 0, "sürümsüz paket sürüm 0 sayılır, sürüm 1 partileriyle karışmaz"
    for kimlik in (parti, parti2):
        geri = _komut(kok, "geri-al", "--parti", kimlik, "--onayla", "--kurulum", str(kok))
        assert geri.returncode == 0, geri.stdout + geri.stderr
    sonra = _komut(kok, "yukle", "--kaynak", str(tmp_path / "p3"), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert sonra.returncode == 0, sonra.stdout + sonra.stderr
    assert "anahtar_surumu\t2\n" in sonra.stdout


def test_anahtar_surumu_bozuksa_reddedilir(tmp_path):
    from mdorm.nexus_oku import anahtar_surumu_oku

    assert anahtar_surumu_oku(tmp_path) == "0"
    for ham, beklenen in ((1, "1"), ("02", "2"), ("", "0")):
        (tmp_path / "paket.json").write_text(json.dumps({"bicim_surumu": "1.1", "anahtar_surumu": ham}), encoding="utf-8")
        assert anahtar_surumu_oku(tmp_path) == beklenen
    for ham in ("v1", -1, 1.5, True, [1]):
        (tmp_path / "paket.json").write_text(json.dumps({"bicim_surumu": "1.1", "anahtar_surumu": ham}), encoding="utf-8")
        try:
            anahtar_surumu_oku(tmp_path)
        except MdormError as hata:
            assert hata.kod == "BICIM"
        else:
            raise AssertionError(ham)


def test_aday_anahtari_yirmi_bin_reddedilmez():
    spec = {"hedef": "aday_ref", "rol": "belirtec", "alan": "aday_ref", "bicim": "", "ayrac": "|", "degerler": []}
    anahtar = bytes(range(32))
    for sira in range(20000):
        ozet = hashlib.sha256(f"tohum-{sira}".encode()).hexdigest()
        for anahtar_metin in (f"K{ozet[:14]}", f"U{ozet[:14]}", f"C{ozet[:14]}", f"N{ozet[:14]}", f"M{ozet[:14]}", f"T{sira % 1000:03d}-{sira}", f"K{ozet[:14]}~{ozet[:6]}"):
            assert aday_anahtar_mi(anahtar_metin)
            _v2_yaz(anahtar, spec, anahtar_metin)


def test_paket_yuklenir_ve_ham_kalmaz(client, tmp_path):
    kok = client and None
    kok = __import__("tests.e2e.kurulum", fromlist=["kurulum_koku"]).kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    bilgi = uret(paket)
    govde = "\ufeffaday_anahtari;kod\r\nK0123456789abcd;SATICI-YOK\r\n".encode("utf-8")
    (paket / "satis_elemani_aday.csv").write_bytes(govde)
    ozet = json.loads((paket / "paket.json").read_text(encoding="utf-8"))
    metin = govde.decode("utf-8-sig")
    ozet["dosyalar"]["satis_elemani_aday.csv"] = {"satir": 1, "bayt": len(govde), "sha256": hashlib.sha256(govde).hexdigest()}
    (paket / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    esleme = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    assert "\nyazilan\t0\n" not in "\n" + yuk.stdout + "\n"
    assert "dosya\tparty_aday.csv" in yuk.stdout
    assert bilgi["vkn"] not in yuk.stdout + yuk.stderr
    _yok(yuk.stdout + yuk.stderr + _dokum(), bilgi["vkn"], bilgi["ortak"], bilgi["mal"])
    assert "120.01.0001" in _dokum()
    assert "SATICI-YOK" not in _dokum()


def test_paket_ozeti_ve_ek_kolon(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    bilgi = uret(paket)
    ozet = json.loads((paket / "paket.json").read_text(encoding="utf-8"))
    ozet["bicim_surumu"] = "2.0"
    (paket / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    esleme_yol = _esleme_yaz(kok)
    surum = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert surum.returncode == 3
    assert "Biçim sürümü uyumsuz." in surum.stdout
    assert bilgi["vkn"] not in surum.stdout
    ozet["bicim_surumu"] = "1.0"
    ozet["dosyalar"]["party_aday.csv"]["bayt"] = 1
    (paket / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    bayt = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert bayt.returncode == 3 and "party_aday.csv" in bayt.stdout and bilgi["vkn"] not in bayt.stdout
    ozet = json.loads((paket / "paket.json").read_text(encoding="utf-8"))
    gercek = uret(paket)
    ozet = json.loads((paket / "paket.json").read_text(encoding="utf-8"))
    ozet["bicim_surumu"] = "1.1"
    (paket / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    metin = (paket / "party_aday.csv").read_text(encoding="utf-8-sig")
    bas, _, kalan = metin.partition("\r\n")
    (paket / "party_aday.csv").write_bytes(("\ufeff" + bas + ";Fazla\r\n" + kalan.replace("\r\n", ";\r\n", 1) if False else "").encode())
    satirlar = metin.splitlines()
    baslik = satirlar[0] + ";Fazla"
    govde = [sat + ";" for sat in satirlar[1:]]
    (paket / "party_aday.csv").write_bytes(("\ufeff" + "\r\n".join([baslik, *govde]) + "\r\n").encode("utf-8"))
    # özet artık bayt tutmaz; küçük sürümde fazla kolon uyarıdır, dosya özeti bu sınamada kapalı
    (paket / "paket.json").unlink()
    plan = esleme()
    plan["bicim_surumu"] = "1.0"
    esleme_yol = _esleme_yaz(kok, plan)
    # paket 1.1 olmadan fazla kolon yüklemeyi keser
    (paket / "paket.json").write_text(json.dumps({"bicim_surumu": "1.1", "dosyalar": {}}), encoding="utf-8")
    fazla = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert fazla.returncode == 0, fazla.stdout + fazla.stderr
    assert "uyari\tkolon\t" in fazla.stdout
    assert gercek["vkn"] not in fazla.stdout


def test_tip_ve_enum(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "paket"
    klasor.mkdir()
    (klasor / "party_aday.csv").write_bytes(
        "\ufeffaday_anahtari;party_type;kimlik_gecerli\r\nK0123456789abcd;TUZEL;2\r\n".encode("utf-8")
    )
    esleme_yol = _esleme_yaz(kok)
    tip = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert tip.returncode == 3 and "kod\tTIP\t" in tip.stdout
    (klasor / "party_aday.csv").write_bytes(
        "\ufeffaday_anahtari;party_type\r\nK0123456789abcd;YABANCI\r\n".encode("utf-8")
    )
    enum = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert enum.returncode == 3 and "kod\tENUM\t" in enum.stdout
    assert all(kod in esleme()["dosyalar"]["party_inceleme_adaylari.csv"]["kolonlar"]["neden_kodu"]["degerler"] for kod in NEDEN)


def test_kod_kabul_ve_gizli_kimlik_red(client, tmp_path):
    import base64
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    tckn = sentetik_tckn()
    iban = sentetik_iban_tr()
    kodlar = ["120", "120.01.001", "120.01.0001", "770.01.01.001", "120-01-001-01", "MLZ-2024-000123", "9900000000017", "100000000000000001", "901:120.01.0001"]
    satir = ["aday_anahtari;kod"]
    for sira, kod in enumerate(kodlar):
        satir.append(f"K{sira:014x};{kod}")
    satir.append(f"Kab000000000001;{vkn[:5]}_{vkn[5:]}")
    (tmp_path / "paket").mkdir()
    (tmp_path / "paket" / "malzeme_kayit.csv").write_bytes(("\ufeff" + "\r\n".join(satir) + "\r\n").encode("utf-8"))
    esleme = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kaynak", str(tmp_path / "paket"), "--esleme", str(esleme), "--kurulum", str(kok))
    assert "120.01.0001" in _dokum()
    _yok(_dokum() + yuk.stdout, vkn)
    gizli = [
        base64.b64encode(vkn.encode()).decode().rstrip("="),
        base64.urlsafe_b64encode(tckn.encode()).decode().rstrip("="),
        "".join(f"%{ord(ch):02X}" for ch in vkn),
        "".join(f"&#{ord(ch)};" for ch in vkn),
        "MASKE-" + vkn + "ab",
        iban,
    ]
    for deger in gizli:
        spec = {"hedef": "ad", "rol": "metin", "alan": "ad", "bicim": "", "ayrac": "|", "degerler": []}
        try:
            yazilan = _v2_yaz(bytes(range(32)), spec, deger)
        except MdormError:
            continue
        assert vkn not in yazilan and tckn not in yazilan and iban not in yazilan


def test_jeton_firma_ve_ebeveyn(client, tmp_path):
    from datetime import datetime, timezone

    from sqlalchemy import text

    from mdorm.nexus_oku import birlestirme_iade, birlestirme_iste, birlestirme_uygula
    from tests.e2e.kurulum import kurulum_koku
    from tests.test_ilerleme_117 import _principal

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    bilgi = uret(paket)
    esleme = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    anahtar = bytes(range(32))
    beklenen = gorunen(belirtec(anahtar, "vkn", bilgi["vkn"]))
    with client.app.state.session_factory() as session:
        vknler = session.execute(text("SELECT alanlar->>'vkn' FROM nexus_satir WHERE alanlar ? 'vkn'")).scalars().all()
        assert vknler and set(vknler) == {beklenen}
        ebeveyn = session.execute(text("SELECT count(*) FROM nexus_satir WHERE tur = 'malzeme_kayit' AND ebeveyn_id IS NOT NULL")).scalar()
        assert int(ebeveyn or 0) >= 1
        cift = session.execute(text("SELECT id FROM nexus_satir WHERE tur = 'party_aday' ORDER BY id LIMIT 2")).scalars().all()
    assert len(cift) >= 2
    from sqlalchemy import create_engine
    import os

    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        try:
            birlestirme_uygula(conn, _principal("POZ-MDM-UZMAN-01"), {"id": "yok", "requested_by": "u-dev-sorumlu"}, datetime.now(timezone.utc))
            raise AssertionError("acan")
        except MdormError as exc:
            assert exc.kod == "DORT_GOZ"
        iste = birlestirme_iste(conn, _principal("POZ-MDM-UZMAN-01"), cift[0], cift[1], datetime.now(timezone.utc))
        birlestirme_iade(conn, _principal("POZ-MDM-KONTROL-01"), {"id": iste["gorev"], "requested_by": "u-dev-sorumlu"}, datetime.now(timezone.utc))
    sahip.dispose()


def test_dogal_kisi_ve_kismi(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    uret(paket)
    esleme = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    with client.app.state.session_factory() as session:
        from sqlalchemy import text

        kisi = session.execute(text("SELECT durum FROM nexus_satir WHERE tur = 'party_aday' AND NOT (alanlar ? 'vkn')")).scalars().all()
    assert kisi and all(durum == "dogrulanmamis_aday" for durum in kisi)
    (paket / "party_aday.csv").write_bytes("\ufeffaday_anahtari;party_type\r\nK0123456789abcd;YABANCI\r\n".encode("utf-8"))
    (paket / "paket.json").unlink()
    kismi = _komut(kok, "yukle", "--kaynak", str(paket), "--esleme", str(esleme), "--kurulum", str(kok))
    assert kismi.returncode == 3
    assert "kod\tENUM\t" in kismi.stdout and "parti\t" in kismi.stdout and "dosya\tparty_aday.csv" in kismi.stdout
    assert "kısmi yazıldı; geri almak için: geri-al --parti " in kismi.stdout
    parti = [satir.split("\t", 1)[1].strip() for satir in kismi.stdout.splitlines() if satir.startswith("parti\t")][0]
    geri = _komut(kok, "geri-al", "--parti", parti, "--onayla", "--kurulum", str(kok))
    assert geri.returncode == 0, geri.stdout + geri.stderr


def test_hucre_tavani_cabuk(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "paket"
    klasor.mkdir()
    bas = time.perf_counter()
    (klasor / "malzeme_aday.csv").write_bytes(("\ufeffaday_anahtari;kod\r\nK0123456789abcd;" + ("A" * 60000) + "\r\n").encode("utf-8"))
    esleme = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert time.perf_counter() - bas < 15
    assert yuk.returncode == 3 and "Hücre okunamadı." in yuk.stdout
    (klasor / "buyuk.jsonl").write_text('{"Kod":"' + ("B" * 2_000_000) + '"}\n', encoding="utf-8")
    plan = {"bicim_surumu": "1.0", "dosyalar": {"buyuk.jsonl": {"tur": "malzeme_aday", "model": "aday", "kolonlar": {"Kod": {"hedef": "kod", "rol": "kod"}}}}}
    (kok / "kucuk.json").write_text(json.dumps(plan), encoding="utf-8")
    bas = time.perf_counter()
    jsonl = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(kok / "kucuk.json"), "--kurulum", str(kok))
    assert time.perf_counter() - bas < 15
    assert jsonl.returncode == 3 and "Hücre okunamadı." in jsonl.stdout


def test_w4_noktali_virgul_baslik(tmp_path):
    from mdorm.nexus_oku import basliklar

    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "malzeme_aday.csv").write_bytes(
        "\ufeffaday_anahtari;kod;ad\r\nC0123456789abcd;KOD-1;Sentetik Ad\r\n".encode("utf-8")
    )
    cikti = basliklar(klasor)
    assert cikti and cikti[0].get("uyari") != "baslik_yok"
    assert cikti[0]["baslik"] == "aday_anahtari|kod|ad"


def test_b138_cnm_ve_bicimsiz():
    assert aday_anahtar_mi("C0123456789abcd")
    assert aday_anahtar_mi("N0123456789abcd")
    assert aday_anahtar_mi("M0123456789abcd")
    assert aday_anahtar_mi("K0123456789abcd~a1b2c3")
    assert aday_anahtar_mi("T901-12")
    assert not aday_anahtar_mi("X0123456789abcd")
    assert not aday_anahtar_mi("C0123")
    spec = {"hedef": "aday_ref", "rol": "belirtec", "alan": "aday_ref", "bicim": "", "ayrac": "|", "degerler": []}
    try:
        _v2_yaz(bytes(range(32)), spec, "X0123456789abcd")
    except MdormError as exc:
        assert exc.kod == "BICIM"
    else:
        raise AssertionError("bicim")


def test_b138_pencere_ve_olcu_adi():
    from mdorm.nexus_maske import kod_kimligi_mi

    vkn = sentetik_vkn()
    tckn = sentetik_tckn()
    for hucre in (vkn + ".0", "0-" + vkn, vkn + "_00", vkn + "-1", vkn + ":1", "1" + vkn, "X" + vkn + "9", "MLZ-" + vkn + "1", vkn + vkn, vkn + tckn, tckn + ".0"):
        assert kod_kimligi_mi(hucre)
        yazilan = _v2_yaz(bytes(range(32)), {"hedef": "kod", "rol": "kod", "alan": "kod", "bicim": "", "ayrac": "|", "degerler": []}, hucre)
        assert vkn not in yazilan and tckn not in yazilan
    for ad in ("PROFIL 40X40X2 6000MM", "CIVATA M8X1.25X30 DIN933", "PLAKA 1500X3000X10 ST37", "LOT 2026/11/17 0001"):
        assert _v2_yaz(bytes(range(32)), {"hedef": "ad", "rol": "metin", "alan": "ad", "bicim": "", "ayrac": "|", "degerler": []}, ad) == ad


def test_b138_anahtar_tabani(tmp_path):
    import base64

    from mdorm.nexus_maske import anahtar_oku, eski_ham_hex

    ham = bytes(range(32))
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "nexus-maske.key").write_text(base64.b64encode(ham).decode() + "\n", encoding="utf-8")
    assert anahtar_oku(tmp_path) == ham
    (tmp_path / "secrets" / "nexus-maske.key").write_text("aa\n", encoding="utf-8")
    try:
        anahtar_oku(tmp_path)
    except MdormError as exc:
        assert "okunamadı" not in exc.mesaj and "kısa" in exc.mesaj
    else:
        raise AssertionError("kisa")
    assert eski_ham_hex(ham + b"\n") == ham.hex()


def _satir_anahtar(sira: int) -> str:
    return f"C{sira:014x}"


def test_b139_1_liste_ve_tamsayi(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    tckn = sentetik_tckn()
    iban = sentetik_iban_tr()
    klasor = tmp_path / "paket"
    klasor.mkdir()
    satirlar = [
        f"{_satir_anahtar(1)};{vkn},120.01.0001;901;1;1",
        f"{_satir_anahtar(2)};120.01.0001,{tckn};901;1;1",
        f"{_satir_anahtar(3)};{iban};901;1;1",
        f"{_satir_anahtar(4)};{vkn[:5]}.{vkn[5:]};901;1;1",
        f"{_satir_anahtar(5)};120.01.0001;{vkn};1;1",
        f"{_satir_anahtar(6)};120.01.0001;901;{vkn};1",
        f"{_satir_anahtar(7)};120.01.0001;901;{tckn};1",
        f"{_satir_anahtar(8)};120.01.0001;901;1;{vkn}",
        f"{_satir_anahtar(9)};120.01.0001,120.01.0002;901,902;12;100000",
    ]
    baslik = "aday_anahtari;kodlar;firmalar;kayit_sayisi;firma_sayisi"
    (klasor / "malzeme_aday.csv").write_bytes(("\ufeff" + baslik + "\r\n" + "\r\n".join(satirlar) + "\r\n").encode("utf-8"))
    esleme_yol = _esleme_yaz(kok)
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    assert "uyari\tbutunluk\tatlandi" in yuk.stdout
    dokum = _dokum()
    _yok(dokum + yuk.stdout + yuk.stderr, vkn, tckn, iban)
    assert "120.01.0001,120.01.0002" in dokum
    assert "901,902" in dokum
    assert "12" in dokum and "100000" in dokum


def test_n139_1_telefon_iban_virgul():
    vkn = sentetik_vkn()
    spec = {"hedef": "ad", "rol": "metin", "alan": "ad", "bicim": "", "ayrac": "|", "degerler": []}
    anahtar = bytes(range(32))
    for hucre in ("0500 000 00 00", "05000000000", "905000000000", "4000000000000002", "Firma " + vkn[:5] + "," + vkn[5:], "Firma " + vkn[:5] + "/" + vkn[5:]):
        yazilan = _v2_yaz(anahtar, spec, hucre)
        assert vkn not in yazilan and yazilan.startswith("MASKE-")
    banka = "37040044"
    hesap = "0532013000"
    ham = f"DE00{banka}{hesap}"
    rakam = "".join(karakter if karakter.isdigit() else str(ord(karakter) - 55) for karakter in ham[4:] + "DE00")
    denetim = 98 - (int(rakam) % 97)
    yabanci = f"DE{denetim:02d} {banka[:4]} {banka[4:]} {hesap[:4]} {hesap[4:6]} {hesap[6:]}"
    yazilan = _v2_yaz(anahtar, spec, "Banka " + yabanci)
    assert yabanci not in yazilan and yazilan.startswith("MASKE-")


def test_n139_4_paket_butunlugu(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    uret(paket)
    (paket / "party_aday.csv").unlink()
    esleme_yol = _esleme_yaz(kok)
    yok = _komut(kok, "yukle", "--kuru", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert yok.returncode == 3 and "Dosya pakette yok: party_aday.csv" in yok.stdout
    ozet = json.loads((paket / "paket.json").read_text(encoding="utf-8"))
    ozet["bicim_surumu"] = ""
    (paket / "paket.json").write_text(json.dumps(ozet), encoding="utf-8")
    bos = _komut(kok, "yukle", "--kuru", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert bos.returncode == 3 and "Biçim sürümü boş." in bos.stdout


def test_n139_5_anahtar_hex_ve_parmak(tmp_path):
    from mdorm.nexus_maske import anahtar_oku, belirtec, parmak_uyari, parmak_yaz

    ham = bytes(range(32))
    yol = tmp_path / "eski.key"
    yol.write_bytes(ham + b"\n")
    hedef = tmp_path / "yeni.key"
    cikti = _komut(tmp_path, "anahtar-hex", "--dosya", str(yol), "--cikti", str(hedef))
    assert cikti.returncode == 0, cikti.stdout + cikti.stderr
    assert ham.hex() not in cikti.stdout + cikti.stderr
    assert hedef.read_text(encoding="ascii").strip() == ham.hex()
    kok = tmp_path / "kur"
    (kok / "secrets").mkdir(parents=True)
    (kok / "secrets" / "nexus-maske.key").write_bytes(hedef.read_bytes())
    assert anahtar_oku(kok) == ham
    assert belirtec(anahtar_oku(kok), "vkn", "0000000000") == belirtec(ham, "vkn", "0000000000")
    parmak_yaz(kok, ham)
    assert parmak_uyari(kok, ham) is False
    (kok / "secrets" / "nexus-maske.key").write_text(bytes(range(1, 33)).hex() + "\n", encoding="ascii")
    assert parmak_uyari(kok, anahtar_oku(kok)) is True


def test_b139_kapali_liste_ve_tamsayi(monkeypatch):
    monkeypatch.setenv("MDORM_NEXUS_ACIK_AD", "0")
    vkn = sentetik_vkn()
    liste = {"hedef": "kodlar", "rol": "liste", "alan": "kodlar", "bicim": "", "ayrac": ",", "degerler": []}
    try:
        _v2_yaz(bytes(range(32)), liste, vkn + ",901")
    except MdormError as exc:
        assert exc.kod == "RED"
    else:
        raise AssertionError("liste")
    acik = _v2_yaz(bytes(range(32)), liste, "901,902")
    assert acik.startswith("MASKE-") and "901" not in acik
    sayi = _v2_yaz(bytes(range(32)), {"hedef": "kayit_sayisi", "rol": "tamsayi", "alan": "kayit_sayisi", "bicim": "", "ayrac": ",", "degerler": []}, "12")
    assert sayi.startswith("MASKE-")
