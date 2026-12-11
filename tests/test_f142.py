"""0.1.142. Windows sınama koşumu. Güvenlik kararı gevşetilmez."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

from mdorm.gerial import _run


def test_psql_bos_hata_cikis_kodu(monkeypatch):
    def sahte(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 2, "", "psql: error:\n")

    monkeypatch.setattr("mdorm.gerial._calistir", sahte)
    with pytest.raises(RuntimeError, match=r"psql: error: psql cikis 2"):
        _run(["/opt/pgsql/bin/psql", "-c", "SELECT 1"], {})


def test_psql_hata_kuyrugu_bos(monkeypatch):
    def sahte(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 2, "", "")

    monkeypatch.setattr("mdorm.gerial._calistir", sahte)
    with pytest.raises(RuntimeError, match=r"^psql cikis 2$"):
        _run(["/opt/pgsql/bin/psql", "-c", "SELECT 1"], {})


def test_psql_dolu_hata_aynen(monkeypatch):
    def sahte(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 2, "", "psql: error: connection refused\n")

    monkeypatch.setattr("mdorm.gerial._calistir", sahte)
    with pytest.raises(RuntimeError, match=r"^psql: error: connection refused$"):
        _run(["/opt/pgsql/bin/psql", "-c", "SELECT 1"], {})


def test_pg_dump_pgbin_tam_yol(monkeypatch, tmp_path: Path):
    from tests.test_b135 import _pg_dump_yol

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    ad = "pg_dump.exe" if os.name == "nt" else "pg_dump"
    (bin_dir / ad).write_bytes(b"")
    monkeypatch.setenv("PGBIN", str(bin_dir))
    yol = Path(_pg_dump_yol())
    assert yol == (bin_dir / ad)
    assert yol.is_absolute()
    monkeypatch.delenv("PGBIN", raising=False)
    monkeypatch.setenv("PG_BIN", str(bin_dir))
    assert Path(_pg_dump_yol()) == bin_dir / ad


def test_os_open_o_binary():
    import ast

    kok = Path(__file__).resolve().parents[1] / "mdorm"
    bulunan = 0
    for yol in kok.rglob("*.py"):
        agac = ast.parse(yol.read_text(encoding="utf-8"), filename=str(yol))
        for dugum in ast.walk(agac):
            if not isinstance(dugum, ast.Call) or not isinstance(dugum.func, ast.Attribute):
                continue
            if dugum.func.attr != "open" or not isinstance(dugum.func.value, ast.Name) or dugum.func.value.id != "os":
                continue
            bulunan += 1
            assert "O_BINARY" in ast.unparse(dugum), yol.name
    assert bulunan >= 3


def test_ayrac_redos_ve_diger_kaliplar():
    import time

    from mdorm.nexus_maske import _iban_var, _kart_var, _telefon_mi, liste_birlesik_gizli, tasiyan_mi
    from mdorm.nexus_oku import _v2_yaz

    def yaz(rol: str, deger: str) -> None:
        spec = {"hedef": "alan", "rol": rol, "alan": "alan", "bicim": "", "ayrac": ",", "degerler": []}
        _v2_yaz(bytes(range(32)), spec, deger)

    for karakter in "- .()_/\t":
        hucre = karakter * 4000
        for rol in ("metin", "kod", "liste"):
            bas = time.perf_counter()
            try:
                yaz(rol, hucre)
            except Exception:
                pass
            assert time.perf_counter() - bas < 0.1
        bas = time.perf_counter()
        _telefon_mi(hucre)
        _kart_var(hucre)
        _iban_var(hucre)
        liste_birlesik_gizli(hucre, ",")
        tasiyan_mi(hucre)
        assert time.perf_counter() - bas < 0.1
    rakam = "1" * 4000
    bas = time.perf_counter()
    _kart_var(rakam)
    _iban_var(rakam)
    liste_birlesik_gizli(rakam, ",")
    assert time.perf_counter() - bas < 0.1


def test_anahtar_kodlama_ve_ustune_yaz(tmp_path: Path):
    from mdorm.nexus_maske import anahtar_oku
    from tests.test_nexus_135 import _komut

    ham = bytes(range(32))
    kaynak = tmp_path / "ham.key"
    kaynak.write_bytes(ham + b"\n")
    for govde in ((ham.hex() + "\r\n").encode("utf-16"), b"\xef\xbb\xbf" + ham.hex().encode("ascii") + b"\r\n"):
        metin = tmp_path / "bozuk.key"
        metin.write_bytes(govde)
        cikti = tmp_path / "cikti.key"
        if cikti.exists():
            cikti.unlink()
        sonuc = _komut(tmp_path, "anahtar-hex", "--dosya", str(metin), "--cikti", str(cikti))
        assert sonuc.returncode == 3, sonuc.stdout + sonuc.stderr
        assert "kodlaması" in sonuc.stdout
        assert ham.hex() not in sonuc.stdout + sonuc.stderr
        assert not cikti.exists()
    kok = tmp_path / "kur"
    (kok / "secrets").mkdir(parents=True)
    (kok / "secrets" / "nexus-maske.key").write_bytes((ham.hex() + "\r\n").encode("utf-16"))
    assert anahtar_oku(kok) == ham
    hedef = tmp_path / "var.key"
    hedef.write_bytes(b"eski-icerik\n")
    eski = hedef.read_bytes()
    reddedilen = _komut(tmp_path, "anahtar-hex", "--dosya", str(kaynak), "--cikti", str(hedef))
    assert reddedilen.returncode == 3
    assert hedef.read_bytes() == eski
    assert ham.hex() not in reddedilen.stdout + reddedilen.stderr
    yazilan = _komut(tmp_path, "anahtar-hex", "--dosya", str(kaynak), "--cikti", str(hedef), "--ustune-yaz")
    assert yazilan.returncode == 0, yazilan.stdout + yazilan.stderr
    assert hedef.read_bytes() == (ham.hex() + "\n").encode("ascii")
    assert ham.hex() not in yazilan.stdout + yazilan.stderr
    ayni = _komut(tmp_path, "anahtar-hex", "--dosya", str(kaynak), "--cikti", str(kaynak), "--ustune-yaz")
    assert ayni.returncode == 3
    assert kaynak.read_bytes() == ham + b"\n"


def test_ayni_yol_bes_bicim(tmp_path: Path):
    from tests.test_nexus_135 import _komut

    dosya = tmp_path / "anahtar.key"
    dosya.write_bytes(bytes(range(32)) + b"\n")
    adaylar = [
        dosya,
        dosya.resolve(),
        Path(os.path.abspath(dosya)),
        dosya.parent / "." / dosya.name,
        dosya.parent / "alt" / ".." / dosya.name,
    ]
    for aday in adaylar:
        sonuc = _komut(tmp_path, "anahtar-hex", "--dosya", str(dosya), "--cikti", str(aday))
        assert sonuc.returncode == 3, str(aday)
        assert dosya.read_bytes().endswith(b"\n")


def test_onalti_hane_dort_rol_ve_tutar_korpusu():
    from mdorm.nexus_maske import _luhn
    from mdorm.nexus_oku import _v2_yaz
    from mdorm.validators import vkn_gecerli

    def yaz(rol: str, deger: str, ayrac: str = "|") -> str:
        spec = {"hedef": "alan", "rol": rol, "alan": "alan", "bicim": "", "ayrac": ayrac, "degerler": []}
        try:
            return _v2_yaz(bytes(range(32)), spec, deger)
        except Exception:
            return "ERR"

    duz = "1111111111111116"
    assert not _luhn(duz)
    gruplar = [duz, "1111-1111-1111-1116", "1111.1111.1111.1116", "1111_1111_1111_1116", "1111/1111/1111/1116"]
    for hucre in gruplar:
        for rol in ("kod", "metin", "liste", "tamsayi"):
            if rol == "tamsayi" and not hucre.isdigit():
                continue
            ayrac = "," if rol == "liste" else "|"
            cikti = yaz(rol, hucre, ayrac)
            assert cikti.startswith("MASKE-") and hucre not in cikti
    assert yaz("metin", "8690000000109") == "8690000000109"
    assert yaz("metin", "800000000000000000") == "800000000000000000"
    assert yaz("tamsayi", "100000") == "100000"
    govde = "3600000000000"
    toplam = 0
    katla = True
    for karakter in reversed(govde):
        sayi = int(karakter)
        if katla:
            sayi *= 2
            if sayi > 9:
                sayi -= 9
        toplam += sayi
        katla = not katla
    diners = govde + str((10 - (toplam % 10)) % 10)
    assert _luhn(diners) and len(diners) == 14
    assert yaz("metin", diners).startswith("MASKE-")
    ham = 0
    for sira in range(200):
        kod = f"5{sira:09d}"
        if vkn_gecerli(kod):
            continue
        assert yaz("kod", kod) == kod
        ham += 1
    assert ham > 150
    for sira in range(80):
        for hucre in (
            f"{sira}.234.567,89 TL",
            f"{sira:03d}.456.789,12 TL",
            f"+{sira}.500.000,00 TL",
            "+12.500.000,00 TL",
            "+50000000",
        ):
            assert yaz("metin", hucre) == hucre
            assert not yaz("liste", hucre, ",").startswith("MASKE-")


_AD_OZET = {
    "aa9df41d0b95391ed59f979050638863cfc4ea595508191afc6a743fe776343f",
    "d6cf8e6ccc742e44d0f00c9f36db5f64c0a65f33dcc34a953ec27fb902864f1f",
    "94e0da2ff29a8bd9e8147b21f7774180710649ec561541f3c1979219db70eccf",
    "5084ce23f371143579e845002dfcfb0949051007f37f7edf9bd3d4ab61f26fa4",
    "fab7ab8b134e15882ff0720211504ba2dae06729a1b789f75f56fbccaa023bbc",
    "d031ae1c0060391968a99488555b98f0fc6777defc956a9b7fd8ccaa0a836440",
    "4d041cfea263eb620a6c2054a7de0e2e35bce5194d17e0ebb59b719e8f709b85",
}
_PROFIL = re.compile(r"(?i)users\\(?!public\b)(?!\.\.\.)[A-Za-z0-9]")
_OZEL_IP = re.compile(r"\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b")
_BOYUT = 20 * 1024 * 1024


def _ad_var(metin: str) -> bool:
    if _PROFIL.search(metin) or _OZEL_IP.search(metin):
        return True
    for parca in re.findall(r"[A-Za-z0-9._-]{4,}", metin):
        if hashlib.sha256(parca.casefold().encode()).hexdigest() in _AD_OZET:
            return True
    return False


def _arsiv_mi(ad: str, veri: bytes) -> bool:
    low = ad.lower()
    return low.endswith((".tar", ".tar.gz", ".tgz", ".zip")) or veri[:2] in (b"PK", b"\x1f\x8b")


def _arsiv_uyeleri(veri: bytes):
    import io
    import tarfile
    import zipfile

    if veri[:2] == b"PK":
        try:
            paket = zipfile.ZipFile(io.BytesIO(veri))
        except zipfile.BadZipFile:
            return
        for ad in paket.namelist():
            if ad.endswith("/"):
                continue
            yield ad, paket.read(ad)
        return
    try:
        paket = tarfile.open(fileobj=io.BytesIO(veri), mode="r:*")
    except tarfile.TarError:
        return
    for uye in paket.getmembers():
        if not uye.isfile():
            continue
        dosya = paket.extractfile(uye)
        if dosya is None:
            continue
        yield uye.name, dosya.read()


def _derin(ad: str, veri: bytes, derinlik: int, etiket: str):
    if derinlik > 5 or len(veri) > _BOYUT:
        return
    if b"\x00" not in veri[:512]:
        try:
            yield etiket, veri.decode("utf-8")
        except UnicodeDecodeError:
            pass
    if derinlik >= 5 or not _arsiv_mi(ad, veri):
        return
    for alt_ad, alt in _arsiv_uyeleri(veri):
        yield from _derin(alt_ad, alt, derinlik + 1, f"{etiket}:{alt_ad}")


def _metinler(kok: Path):
    atla = {".git", ".venv", "var", "__pycache__", "wheelhouse"}
    # W-145-8: kurulumun hedefte ürettiği, zip'te olmayan çalışma dosyası. Yalnız bu ad dışarıda kalır.
    kurulum_uretimi = {"install-manifest.json"}
    for yol in kok.rglob("*"):
        if not yol.is_file() or any(parca in atla for parca in yol.parts):
            continue
        if yol.parent == kok and yol.name in kurulum_uretimi:
            continue
        if yol.suffix.lower() == ".whl":
            continue
        if yol.suffix.lower() in {".py", ".md", ".ps1", ".json", ".txt", ".yaml", ".yml", ".sql"}:
            yield str(yol.relative_to(kok)), yol.read_text(encoding="utf-8", errors="replace")
        if yol.suffix.lower() in {".tar", ".gz", ".tgz", ".zip"}:
            yield from _derin(yol.name, yol.read_bytes(), 1, str(yol.relative_to(kok)))


def test_gercek_kullanici_yolu_yok():
    kok = Path(__file__).resolve().parents[1]
    for ad, metin in _metinler(kok):
        assert not _ad_var(metin), ad


def test_redos_yukle_iki_saniye(client, tmp_path: Path):
    import time

    from tests.e2e.kurulum import kurulum_koku
    from tests.test_nexus_135 import _anahtar, _komut
    from tests.test_nexus_bicim import _esleme_yaz

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "paket"
    klasor.mkdir()
    (klasor / "malzeme_aday.csv").write_bytes(("\ufeffaday_anahtari;kod\r\nK0123456789abcd;" + ("-" * 4000) + "\r\n").encode("utf-8"))
    esleme = _esleme_yaz(kok)
    # W-145-7: süreç açılışı ve modül içe aktarımı (Windows'ta yaklaşık 2 sn) ölçüm dışıdır.
    # Aynı komutun boş paketle süresi taban alınır; 2 sn sınırı yalnız yükleme aşamasına uygulanır.
    bos = tmp_path / "bos"
    bos.mkdir()
    (bos / "malzeme_aday.csv").write_bytes("\ufeffaday_anahtari;kod\r\nK0123456789abcd;A1\r\n".encode("utf-8"))
    bas = time.perf_counter()
    _komut(kok, "yukle", "--kuru", "--kaynak", str(bos), "--esleme", str(esleme), "--kurulum", str(kok))
    taban = time.perf_counter() - bas
    bas = time.perf_counter()
    yuk = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    sure = time.perf_counter() - bas
    assert sure - taban < 2, (sure, taban)
    assert sure < taban + 2
    assert "Traceback" not in (yuk.stdout + yuk.stderr)


def _yaz_rol(rol: str, deger: str, ayrac: str = "|", alan: str = "alan") -> str:
    from mdorm.nexus_oku import _v2_yaz

    spec = {"hedef": alan, "rol": rol, "alan": alan, "bicim": "", "ayrac": ayrac, "degerler": []}
    try:
        cikti = _v2_yaz(bytes(range(32)), spec, deger)
    except Exception:
        return "RED"
    if str(cikti).startswith("MASKE-"):
        return "MASKE"
    if cikti == deger or (rol == "liste" and deger.replace(" ", "") in str(cikti).replace(" ", "")):
        return "RAW"
    return "RAW"


def test_tutar_siniri_kimligi_gizler():
    from mdorm.validators import sentetik_iban_tr, sentetik_tckn, sentetik_vkn

    for _ in range(200):
        vkn = sentetik_vkn()
        tckn = sentetik_tckn()
        iban = sentetik_iban_tr()
        for govde in (vkn, tckn, iban):
            for hucre in (
                govde + ".000,00",
                govde + ".123,45",
                govde + ".123.456,78",
                "1.234," + govde,
                "12.345.678," + govde,
            ):
                for rol in ("kod", "metin", "liste", "tamsayi"):
                    ayrac = "," if rol == "liste" else "|"
                    assert _yaz_rol(rol, hucre, ayrac) != "RAW"
    for sira in range(40):
        for hucre in (f"{sira}.234.567,89 TL", f"+{sira}.500.000,00 TL", "123.456.789,12 TL", "+12.500.000,00 TL"):
            assert _yaz_rol("metin", hucre) == "RAW"
            assert _yaz_rol("liste", hucre, ",") == "RAW"


def test_e164_ve_tireli_telefon():
    for hucre in ("+4915112345678", "+447911123456", "+12025550123", "+33123456789", "+49-151-12345678"):
        assert _yaz_rol("metin", hucre) == "MASKE"
        assert _yaz_rol("liste", hucre, ",") == "MASKE"
    assert _yaz_rol("metin", "+50000000") == "RAW"


def test_asiri_belirtec_geri_gelmez():
    from mdorm.nexus_maske import kod_kimligi_mi

    for sira in range(80):
        siparis = f"45{sira:08d}"
        if not kod_kimligi_mi(siparis):
            assert _yaz_rol("metin", siparis) == "RAW"
        parca = f"212{sira:07d}"
        if not kod_kimligi_mi(parca):
            assert _yaz_rol("metin", parca) == "RAW"
    assert _yaz_rol("metin", "212-000-00-00") == "RAW"
    assert _yaz_rol("kod", "212-000-00-00") == "RAW"
    assert _yaz_rol("metin", "01.02.2024 - 03.04.2026") == "RAW"
    assert _yaz_rol("metin", "2024-01-01/2024-06-01") == "RAW"
    assert _yaz_rol("metin", "12345678 87654321") == "RAW"
    assert _yaz_rol("metin", "1500 2000 3000 4000") == "MASKE"
    assert _yaz_rol("metin", "Kart 4000000000000002") == "MASKE"
    assert _yaz_rol("metin", "4000-0000-0000-0002") == "MASKE"
    assert _yaz_rol("metin", "8690000000109") == "RAW"
    assert _yaz_rol("metin", "800000000000000000") == "RAW"
    assert _yaz_rol("metin", "5320000001") == "MASKE"
    assert _yaz_rol("kod", "5320000001") == "RAW"


def test_karisik_hucre_sureleri():
    import time

    karisik = [
        "-" * 4000,
        " " * 4000,
        "." * 4000,
        "(" * 4000,
        "_" * 4000,
        "/" * 4000,
        ("1 " * 2000)[:4000],
        ("123." * 1000)[:4000],
        ("TR12 " * 800)[:4000],
    ]
    for hucre in karisik:
        for rol in ("metin", "kod", "liste"):
            bas = time.perf_counter()
            _yaz_rol(rol, hucre, ",")
            assert time.perf_counter() - bas < 0.5


def test_sabit_hat_parantez_ve_baglam():
    from mdorm.nexus_maske import kod_kimligi_mi

    say = {ad: 0 for ad in ("paren", "bitisik", "bosluk", "tire", "ciplak")}
    for sira in range(200):
        alan = 200 + (sira % 70)
        grup = f"{alan}{(sira * 17) % 1000:03d}{(sira * 3) % 100:02d}{(sira * 9) % 100:02d}"
        if kod_kimligi_mi(grup):
            continue
        bicim = {
            "paren": f"({alan}) {grup[3:6]} {grup[6:8]} {grup[8:10]}",
            "bitisik": f"({alan}){grup[3:]}",
            "bosluk": f"{alan} {grup[3:6]} {grup[6:8]} {grup[8:10]}",
            "tire": f"{alan}-{grup[3:6]}-{grup[6:8]}-{grup[8:10]}",
            "ciplak": grup,
        }
        for ad, hucre in bicim.items():
            say[ad] += 1
            for rol in ("metin", "liste", "kod"):
                ayrac = "," if rol == "liste" else "|"
                sonuc = _yaz_rol(rol, hucre, ayrac)
                if ad in {"paren", "bitisik"}:
                    assert sonuc == "MASKE"
                elif rol == "kod" and ad == "bosluk":
                    assert sonuc != "MASKE"
                else:
                    assert sonuc == "RAW"
                assert _yaz_rol(rol, hucre, ayrac, alan="telefon") == "MASKE"
    assert all(adet >= 150 for adet in say.values())


def test_tireli_telefon_hane_siniri():
    for hucre in ("+1-2-3", "+10-20-30 mm", "+5-10-15", "Tolerans +0-3-5", "+3-12-2026", "+9-0-0", "Surum +2-4-6-8"):
        assert _yaz_rol("metin", hucre) == "RAW"
    for hucre in ("+49-151-12345678", "+44-7911-123456", "+1-415-555-0100"):
        assert _yaz_rol("metin", hucre) == "MASKE"
        assert _yaz_rol("liste", hucre, ",") == "MASKE"


def test_iban_harfe_yapisik_ve_00_grup():
    from mdorm.validators import sentetik_iban_tr

    iban = sentetik_iban_tr()
    assert _yaz_rol("metin", "x" + iban) == "MASKE"
    assert _yaz_rol("liste", "x" + iban, ",") == "MASKE"
    assert _yaz_rol("metin", "PROFIL 40X40X2 6000MM") == "RAW"
    assert _yaz_rol("metin", "xTR000000000000000000000000") == "RAW"
    for hucre in ("00 49 151 12345678", "00 44 7911 123456", "00 1 202 555 0123"):
        assert _yaz_rol("metin", hucre) == "MASKE"
        assert _yaz_rol("liste", hucre, ",") == "MASKE"
