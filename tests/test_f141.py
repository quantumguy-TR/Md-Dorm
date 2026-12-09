"""0.1.141. Sentetik değer. Ham anahtar ve kimlik çıktıya girmez."""

from __future__ import annotations

import os

from mdorm.nexus_oku import _v2_yaz
from mdorm.validators import iban_gecerli, sentetik_iban_tr, sentetik_tckn, sentetik_vkn

_ANAHTAR = bytes(range(32))


def _yaz(rol: str, deger: str, ayrac: str = "|") -> str:
    spec = {"hedef": "alan", "rol": rol, "alan": "alan", "bicim": "", "ayrac": ayrac, "degerler": []}
    return _v2_yaz(_ANAHTAR, spec, deger)


def _gizli(rol: str, deger: str, ayrac: str = "|") -> None:
    yazilan = _yaz(rol, deger, ayrac)
    assert yazilan.startswith("MASKE-") and deger not in yazilan


def _acik(rol: str, deger: str, ayrac: str = "|") -> None:
    assert _yaz(rol, deger, ayrac) == deger


def _iban(ulke: str, govde: str) -> str:
    rakam = "".join(karakter if karakter.isdigit() else str(ord(karakter) - 55) for karakter in govde + ulke + "00")
    denetim = 98 - (int(rakam) % 97)
    return f"{ulke}{denetim:02d}{govde}"


def _tire(metin: str) -> str:
    return "-".join(metin[i:i + 4] for i in range(0, len(metin), 4))


def test_f1_anahtar_cikti_dosyaya(tmp_path):
    from mdorm.nexus_maske import anahtar_oku, belirtec
    from tests.test_nexus_135 import _komut

    ham = bytes(range(32))
    kaynak = tmp_path / "ham.key"
    kaynak.write_bytes(ham + b"\n")
    cikti = tmp_path / "cikti.key"
    sonuc = _komut(tmp_path, "anahtar-hex", "--dosya", str(kaynak), "--cikti", str(cikti))
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    birlesik = sonuc.stdout + sonuc.stderr
    assert ham.hex() not in birlesik
    assert "Maske anahtarı yazıldı." in sonuc.stdout
    assert cikti.read_bytes() == (ham.hex() + "\n").encode("ascii")
    if os.name != "nt":
        assert cikti.stat().st_mode & 0o777 == 0o600
    kok = tmp_path / "kur"
    (kok / "secrets").mkdir(parents=True)
    (kok / "secrets" / "nexus-maske.key").write_bytes(cikti.read_bytes())
    okunan = anahtar_oku(kok)
    assert okunan == ham
    for alan, deger in (("vkn", sentetik_vkn()), ("tckn", sentetik_tckn()), ("iban", sentetik_iban_tr())):
        assert belirtec(okunan, alan, deger) == belirtec(ham, alan, deger)
    ayni = _komut(tmp_path, "anahtar-hex", "--dosya", str(kaynak), "--cikti", str(kaynak.resolve()))
    assert ayni.returncode == 3
    assert "aynı" in ayni.stdout
    assert ham.hex() not in ayni.stdout + ayni.stderr
    assert kaynak.read_bytes() == ham + b"\n"
    metin = tmp_path / "metin.key"
    metin.write_text(ham.hex() + "\n", encoding="ascii")
    metin_cikti = tmp_path / "metin-cikti.key"
    reddedilen = _komut(tmp_path, "anahtar-hex", "--dosya", str(metin), "--cikti", str(metin_cikti))
    assert reddedilen.returncode == 3
    assert "zaten metin" in reddedilen.stdout
    assert ham.hex() not in reddedilen.stdout + reddedilen.stderr
    assert not metin_cikti.exists()
    import base64

    b64 = tmp_path / "b64.key"
    b64.write_text(base64.b64encode(ham).decode("ascii") + "\n", encoding="ascii")
    b64_cikti = tmp_path / "b64-cikti.key"
    b64_sonuc = _komut(tmp_path, "anahtar-hex", "--dosya", str(b64), "--cikti", str(b64_cikti))
    assert b64_sonuc.returncode == 3
    assert "zaten metin" in b64_sonuc.stdout
    assert ham.hex() not in b64_sonuc.stdout + b64_sonuc.stderr
    assert base64.b64encode(ham).decode("ascii") not in b64_sonuc.stdout + b64_sonuc.stderr
    assert not b64_cikti.exists()
    kisa = tmp_path / "kisa.key"
    kisa.write_bytes(bytes(range(31)) + b"\n")
    kisa_cikti = tmp_path / "kisa-cikti.key"
    kisa_sonuc = _komut(tmp_path, "anahtar-hex", "--dosya", str(kisa), "--cikti", str(kisa_cikti))
    assert kisa_sonuc.returncode == 3
    assert "kısa" in kisa_sonuc.stdout
    assert not kisa_cikti.exists()
    assert kisa.read_bytes() == bytes(range(31)) + b"\n"


def test_f2_parmak_bozuk_yuklemeyi_dusurmez(client, tmp_path):
    from tests.e2e.kurulum import kurulum_koku
    from tests.nexus_bicim_uretici import uret
    from tests.test_nexus_135 import _anahtar, _komut
    from tests.test_nexus_bicim import _esleme_yaz

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    paket = tmp_path / "paket"
    uret(paket)
    esleme_yol = _esleme_yaz(kok)
    temiz = _komut(kok, "yukle", "--kuru", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
    assert temiz.returncode == 0, temiz.stdout + temiz.stderr
    assert "Traceback" not in temiz.stdout + temiz.stderr
    parmak = kok / "secrets" / "nexus-maske.parmak"
    for govde in (b"", "abcd\n".encode("utf-16"), b"\xef\xbb\xbfabcd\n", b"\xff\xfe\x00\x01"):
        parmak.write_bytes(govde)
        yuk = _komut(kok, "yukle", "--kuru", "--kaynak", str(paket), "--esleme", str(esleme_yol), "--kurulum", str(kok))
        birlesik = yuk.stdout + yuk.stderr
        assert yuk.returncode == temiz.returncode, birlesik
        assert "uyari\tanahtar_parmak\t1" in yuk.stdout
        assert "Traceback" not in birlesik
        assert "abcd" not in birlesik


def test_f3_telefon_kart_iban_belirtec():
    fr = _iban("FR", "00000000000000000000000")
    nl = _iban("NL", "TEST0000000000")
    assert iban_gecerli(fr) and iban_gecerli(nl)
    for hucre in (
        "05320000000",
        "0532-000-00-00",
        "0532.000.00.00",
        "905320000000",
        "00905320000000",
        "90 532 000 00 00",
        "00 90 532 000 00 00",
        "4000000000000002",
        "4000-0000-0000-0002",
    ):
        _gizli("kod", hucre)
    for hucre in (
        "(0532) 000 00 00",
        "+90 (532) 000 00 00",
        "0532.000.00.00",
        "0532/000/00/00",
        "0532_000_00_00",
        "+49 151 00000000",
        "+44 7911 000000",
        "Kart 4000000000000002",
        "Kart 4000-0000-0000-0002",
        "4000-0000-0000-0002",
        _tire(fr),
        _tire(nl),
    ):
        _gizli("metin", hucre)
    for hucre in ("(0532) 000 00 00", "+49 151 00000000", "Kart 4000-0000-0000-0002", _tire(fr)):
        _gizli("liste", hucre, ",")
    for hucre in ("05320000000", "905320000000"):
        _gizli("tamsayi", hucre)
    for hucre in ("120.01.0001", "MLZ-0001234", "5320000000"):
        _acik("kod", hucre)
    _gizli("metin", "5320000000")
    for hucre in ("120.01.0001", "MLZ-0001234"):
        _acik("metin", hucre)
    for hucre in ("PLAKA 1500X3000X10 ST37", "LOT 2026/11/17 0001", "12", "100000"):
        _acik("metin", hucre)
    for hucre in ("12", "100000", "11111111111"):
        _acik("tamsayi", hucre)


def test_f4_liste_ayrac_kimligi_birlestirir():
    vkn = sentetik_vkn()
    tckn = sentetik_tckn()
    iban = sentetik_iban_tr()
    _gizli("liste", f"{vkn[:5]},{vkn[5:]}", ",")
    _gizli("liste", f"{vkn[:3]},{vkn[3:6]},{vkn[6:]}", ",")
    _gizli("liste", f"{tckn[:5]},{tckn[5:]}", ",")
    _gizli("liste", f"{tckn[:3]},{tckn[3:6]},{tckn[6:]}", ",")
    _gizli("liste", ",".join(iban[i:i + 4] for i in range(0, len(iban), 4)), ",")
    _acik("liste", "701,702,703,901,902", ",")


def test_f5_ean_sap_tutar_acik_kalir():
    for hucre in ("8690000000109", "800000000000000000", "123.456.789,12 TL", "0000000017"):
        _acik("metin", hucre)
    _acik("liste", "8690000000109", ",")
    _acik("liste", "8690000000109,8690000000109", ",")
    for hucre in ("8000000000000", "800000000000000000", "12", "100000"):
        _acik("tamsayi", hucre)
    _gizli("metin", "4000000000000002")
    _gizli("kod", "4000000000000002")
