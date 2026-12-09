"""0.1.63 anahtar biçimi, plan değişkeni, BOM ve devralınan ACL."""

from __future__ import annotations

import os
import re
from pathlib import Path

from mdorm.backupcrypto import coz_anahtar, dump_sonucu, encrypt_file
from mdorm.backupkey import plan_backup_key
from mdorm.clm_acl import SID_SYSTEM, parse_sid_acl, private_acl_uygun
from mdorm.yerinde import uygulama_portu, yaz_prova_envanter

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "deploy" / "windows"


def test_hex_ham_bozuk_ve_yanlis_anahtar(tmp_path: Path):
    raw = os.urandom(32)
    assert coz_anahtar(raw) == raw
    assert coz_anahtar(b"\xef\xbb\xbf" + raw) == raw
    for fazla in (b"\xef\xbb\xbf" + raw[:-1], raw + b"\x00"):
        try:
            coz_anahtar(fazla)
        except ValueError:
            pass
        else:
            raise AssertionError("bom veya uzun anahtar kabul edildi")
    hex_body = raw.hex().encode("ascii")
    assert coz_anahtar(hex_body) == raw
    assert coz_anahtar(hex_body + b"\n") == raw
    assert coz_anahtar(hex_body + b"\r\n") == raw
    for broken in (b"abcd", hex_body + b"\n\n", hex_body + b" ", hex_body[:-1], b"zz" * 32):
        try:
            coz_anahtar(broken)
        except ValueError as exc:
            assert "bicimi" in str(exc)
            assert raw.hex() not in str(exc)
        else:
            raise AssertionError("bozuk anahtar kabul edildi")
    source = tmp_path / "a.bin"
    secret = tmp_path / "a.dump.aes"
    source.write_bytes(b"gizli-metin-degil-diske")
    encrypt_file(source, secret, raw)
    blob = secret.read_bytes()
    assert dump_sonucu(blob, raw) == "ACILDI"
    assert dump_sonucu(blob, coz_anahtar(hex_body)) == "ACILDI"
    assert dump_sonucu(blob, os.urandom(32)) == "ACILMADI"
    assert not list(tmp_path.glob("*.dump"))
    yedek = (WIN / "Yedek-Veritabani.ps1").read_text(encoding="utf-8")
    assert "[switch]$Dogrula" in yedek
    assert "ACILDI" in yedek and "ACILMADI" in yedek
    assert "WriteAllBytes" not in yedek


def test_plan_anahtari_switch_uzerine_yazilmaz():
    text = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert "[switch]$Plan" in text
    assert "if ($Plan)" in text
    assert re.search(r"\$plan\s*=", text, re.IGNORECASE) is None
    assert "$yukseltKarari" in text


def test_bomlu_prova_okunur(tmp_path: Path):
    path = tmp_path / "yerinde-prova.json"
    body = '{"yedek_sha256":"' + ("ab" * 32) + '","goc":true,"alembic":"0021_lokasyon"}\n'
    path.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
    yazilan = yaz_prova_envanter(path, {"lokasyon_sayisi": 0, "lokasyon_kodlari": "", "org_sayisi": 0, "org_kodlari": []})
    assert yazilan["uygun"] is True
    assert yazilan["bos_kapsam"]["lokasyon_sayisi"] == 0
    note = (ROOT / "docs" / "YUKSELTME-0.1.65.md").read_text(encoding="utf-8")
    assert "Set-Content -Encoding utf8" not in note
    assert "UTF8Encoding $false" in note


def test_devralinan_ace_ve_acl_etiketi():
    owner = "S-1-5-21-100-200-300-1001"
    parsed_owner, aces = parse_sid_acl(f"OWNER {owner}\nACE {owner} Allow 1 Read\nACE {SID_SYSTEM} Allow 0 Read\n")
    assert parsed_owner == owner
    assert aces[0]["inherited"] is True
    assert aces[1]["inherited"] is False
    assert private_acl_uygun(owner, aces, owner)["uygun"] is False
    eski = parse_sid_acl(f"OWNER {owner}\nACE {owner} Allow FullControl\n")
    assert eski[1][0]["inherited"] is False
    assert eski[1][0]["read"] is True
    plan = plan_backup_key(r"C:\Operator")
    assert plan["acl"] == "sahip-system-administrators"


def test_izole_prova_manifesto_portu():
    kayit = uygulama_portu(None, canli=True)
    assert kayit["port"] == 8741 and kayit["kod"] == "KAYIT" and kayit["kayit"] is True
    assert "bir kez" in kayit["mesaj"]
    assert uygulama_portu({"port": 8741}, canli=True)["port"] == 8741
    for bad in (8000, 55432, 0, 70000, True, "abc"):
        refused = uygulama_portu({"port": bad}, canli=True)
        assert refused["uygun"] is False and refused.get("port") != 8741
    pg = uygulama_portu({"port": 55433}, canli=False, pg_port=55433)
    assert pg["uygun"] is False
    assert uygulama_portu({"port": 18741}, canli=False)["port"] == 18741
    assert uygulama_portu({"port": 8741}, canli=False)["uygun"] is False
    assert uygulama_portu({"port": 18741}, canli=True)["uygun"] is False
    yukselt = (WIN / "Yukselt-Canli.ps1").read_text(encoding="utf-8")
    assert "$hedefPort" in yukselt
    assert "uygulama_portu" in yukselt
    assert "Set-Content -Encoding utf8" not in yukselt
    assert "Write-MdrmAtomicText" in yukselt
    assert "Read-MdrmUtf8Text" in yukselt
    onar = (WIN / "Onar-AnahtarAcl.ps1").read_text(encoding="utf-8")
    assert "Test-MdrmReparseChain" in onar
    assert "py çıkış" in onar
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "UTF8Encoding $false" in ortak
    assert 'Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant", "${user}:(F)")' in ortak
    assert ortak.index('"/grant", "${user}:(F)"') < ortak.index('"/inheritance:r"')


def test_kaplama_test_dosyasi_ve_manifesto_surumu():
    from mdorm import __version__
    from mdorm.overlay import OVERLAY_FILES, guncelle_manifest_metni

    assert any(item.startswith("tests/") for item in OVERLAY_FILES)
    raw = '\ufeff{"urun":"mdorm","surum":"0.1.62.dev0"}\n'
    out = guncelle_manifest_metni(raw, __version__)
    assert not out.startswith(b"\xef\xbb\xbf")
    assert __version__.encode("utf-8") in out
    assert b"0.1.62.dev0" not in out
    guncelle = (WIN / "Guncelle-Betik.ps1").read_text(encoding="utf-8-sig")
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert "Write-MdrmAtomicText" in guncelle
    assert "UTF8Encoding $false" in ortak
    assert "$govde.surum = $stagingVersion" in guncelle


def test_ps1_fonksiyon_adlari_tekrarsiz():
    import collections

    for path in (ROOT / "deploy" / "windows").glob("*.ps1"):
        text = path.read_text(encoding="utf-8-sig")
        names = re.findall(r"(?m)^function\s+([A-Za-z][A-Za-z0-9-]*)", text)
        dupes = [name for name, count in collections.Counter(names).items() if count > 1]
        assert dupes == [], (path.name, dupes)
    ortak = (WIN / "Mdrm-Ortak.ps1").read_text(encoding="utf-8-sig")
    assert ortak.count("function Test-MdrmReparseChain") == 1
    assert "return $true" not in ortak.split("function Test-MdrmReparseChain", 1)[1].split("function ", 1)[0]
    assert "throw $Mesaj" in ortak
    blob = "\n".join(path.read_text(encoding="utf-8-sig") for path in (ROOT / "deploy" / "windows").glob("*.ps1"))
    assert "if (Test-MdrmReparseChain" not in blob
