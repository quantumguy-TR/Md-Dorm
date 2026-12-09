"""0.1.136. Gömülü ham kimlik veritabanına, çıktıya ve ana veri ekranına girmez."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

from sqlalchemy import text

from mdorm.nexus_maske import belirtec
from mdorm.validators import sentetik_vkn
from tests.e2e.kurulum import kurulum_koku
from tests.test_nexus_135 import _anahtar, _esleme, _komut


def _yok(metin: str, *degerler: str) -> None:
    for deger in degerler:
        assert deger and deger not in metin


def _pg_dump_yol() -> str:
    """pg_dump tam yoldur. Önce PGBIN veya PG_BIN, sonra paket düzeni. PATH yedektir."""
    for ortam in ("PGBIN", "PG_BIN"):
        kok = os.environ.get(ortam, "").strip().strip('"')
        if not kok:
            continue
        taban = Path(kok)
        for ad in ("pg_dump.exe", "pg_dump"):
            yol = taban / ad
            if yol.is_file():
                return str(yol)
    from tests.pg_lab import initdb_path, lab_tool

    kaynak = initdb_path()
    if kaynak is not None:
        bulunan = lab_tool(kaynak, "pg_dump")
        if bulunan.is_file():
            return str(bulunan)
    ad = "pg_dump.exe" if os.name == "nt" else "pg_dump"
    bulunan = shutil.which(ad) or shutil.which("pg_dump")
    if not bulunan:
        raise FileNotFoundError("pg_dump bulunamadi. PGBIN veya PG_BIN tam yol ister.")
    return bulunan


def _dokum() -> str:
    adres = os.environ["MDORM_DATABASE_URL_OWNER"].replace("postgresql+psycopg", "postgresql", 1)
    parca = urlsplit(adres)
    ortam = os.environ.copy()
    ortam["PGPASSWORD"] = unquote(parca.password or "")
    proc = subprocess.run(
        [
            _pg_dump_yol(), "-h", parca.hostname or "127.0.0.1", "-p", str(parca.port or 5432),
            "-U", parca.username or "", "-d", parca.path.lstrip("/"),
            "--data-only", "-t", "nexus_satir", "-t", "nexus_parti",
        ],
        env=ortam, capture_output=True, text=True, check=False,
    )
    return proc.stdout + proc.stderr


def test_b135_1_gomulu_deger_yuklenmez(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    ad = "AhmetGizli136"
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "malzeme.jsonl").write_text(
        '{"Ad": {"ic": "' + ad + '"}, "Kod": "SENTETIK-MAL-01"}\n'
        '{"Ad": "kart\\n' + vkn + '", "Kod": "X' + vkn + 'Y"}\n',
        encoding="utf-8",
    )
    (klasor / "malzeme.csv").write_text(
        'Ad,Kod\n"AHMET, GIZLI136","SEN' + vkn + '"\n"\u200b' + vkn + '",SENTETIK-MAL-09\n',
        encoding="utf-8",
    )
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{"malzeme.jsonl":{"tur":"malzeme","kolonlar":{"Ad":"malzeme_ad","Kod":"malzeme_kod"}},'
        '"malzeme.csv":{"tur":"malzeme","ayirac":",","kolonlar":{"Ad":"malzeme_ad","Kod":"malzeme_kod"}}}}',
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    sayfa = client.get("/anaveri")
    birlesik = yuk.stdout + yuk.stderr + _dokum() + sayfa.text
    _yok(birlesik, vkn, ad, "AHMET, GIZLI136")


def test_b135_2_inceleme_metni_ekrana_girer(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    noktali = vkn[:3] + "." + vkn[3:6] + "." + vkn[6:]
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "inceleme.csv").write_text(
        "AdayRef,Neden\nSENTETIK-ADAY-01,ortak " + noktali + " Ahmet Gizli136\n",
        encoding="utf-8",
    )
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{"inceleme.csv":{"tur":"inceleme","ayirac":",","kolonlar":{"AdayRef":"aday_ref","Neden":"inceleme_neden"}}}}',
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    sayfa = client.get("/anaveri")
    birlesik = yuk.stdout + yuk.stderr + _dokum() + sayfa.text
    _yok(birlesik, vkn, noktali, "Ahmet Gizli136")
    with client.app.state.session_factory() as session:
        ham = session.execute(text("SELECT coalesce(string_agg(gorunen || alanlar::text, ' '), '') FROM nexus_satir")).scalar()
    _yok(ham or "", vkn, noktali, "Ahmet Gizli136")


def test_b135_3_basliksiz_deger_basmaz(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "duz.csv").write_text(vkn + ",Ahmet Gizli136\n", encoding="utf-8")
    (klasor / "duz.jsonl").write_text('{"' + vkn + '": "Ahmet Gizli136"}\n', encoding="utf-8")
    bas = _komut(kok, "basliklar", "--kaynak", str(klasor))
    assert bas.returncode == 0, bas.stderr
    assert "uyari\tbaslik_yok" in bas.stdout
    _yok(bas.stdout + bas.stderr, vkn, "Ahmet Gizli136")


def test_normal_vkn_ayni_belirtec():
    anahtar = b"n" * 32
    vkn = sentetik_vkn()
    noktali = vkn[:3] + "." + vkn[3:6] + "." + vkn[6:]
    assert belirtec(anahtar, "vkn", vkn) == belirtec(anahtar, "vkn", " " + noktali + " ")


def test_geri_al_onaydan_sonra_siler(client, tmp_path):
    from datetime import datetime, timezone

    from mdorm.nexus_oku import birlestirme_iste, birlestirme_uygula
    from tests.test_ilerleme_117 import _principal

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "is_ortagi.csv").write_text("Unvan,VKN\nSENTETİK Alfa," + vkn + "\nSENTETİK Beta," + vkn + "\n", encoding="utf-8")
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(_esleme(kok)), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    parti = [satir.split("\t", 1)[1].strip() for satir in yuk.stdout.splitlines() if satir.startswith("parti\t")][0]
    from sqlalchemy import create_engine

    sahip = create_engine(os.environ["MDORM_DATABASE_URL_OWNER"])
    with sahip.begin() as conn:
        cift = conn.execute(text("SELECT id FROM nexus_satir WHERE tur = 'is_ortagi' AND parti_id = :p ORDER BY id LIMIT 2"), {"p": parti}).scalars().all()
        iste = birlestirme_iste(conn, _principal("POZ-MDM-UZMAN-01"), cift[0], cift[1], datetime.now(timezone.utc))
        birlestirme_uygula(conn, _principal("POZ-MDM-KONTROL-01"), {"id": iste["gorev"], "requested_by": "u-dev-sorumlu", "subject_id": iste["konu"]}, datetime.now(timezone.utc))
    geri = _komut(kok, "geri-al", "--parti", parti, "--onayla", "--kurulum", str(kok))
    assert geri.returncode == 0, geri.stdout + geri.stderr
    with sahip.connect() as conn:
        kalan = conn.execute(text("SELECT count(*) FROM nexus_satir WHERE parti_id = :p"), {"p": parti}).scalar()
        gorev = conn.execute(
            text("SELECT status, decision FROM approval_task WHERE id = :id"),
            {"id": iste["gorev"]},
        ).one()
        geri_iz = conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'NEXUS_PARTI_GERI'")).scalar()
        onay_iz = conn.execute(text("SELECT count(*) FROM audit_log WHERE action = 'NEXUS_BIRLESTIRME_ONAY'")).scalar()
    assert kalan == 0
    assert gorev.status == "PARTI_SILINDI"
    assert gorev.decision == "ONAY"
    assert geri_iz == 1
    assert onay_iz == 1
    sahip.dispose()


def test_b136_1_rastgele_anahtar_normal_satir_yuklenir(client, tmp_path):
    import hashlib

    from mdorm.errors import MdormError
    from mdorm.nexus_maske import anahtar_oku
    from mdorm.validators import sentetik_iban_tr, sentetik_tckn

    kok = kurulum_koku(tmp_path)
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (kok / "esleme.json").write_text(
        '{"dosyalar":{"is_ortagi.csv":{"tur":"is_ortagi","ayirac":",","kolonlar":{"Unvan":"unvan","VKN":"vkn","TCKN":"tckn","IBAN":"iban"}}}}',
        encoding="utf-8",
    )
    (kok / "secrets" / "nexus-maske.key").write_text(bytes(range(31)).hex() + "\r\n", encoding="ascii")
    try:
        anahtar_oku(kok)
        raise AssertionError("31 bayt kabul edildi")
    except MdormError as exc:
        assert "kısa" in exc.mesaj
    (kok / "secrets" / "nexus-maske.key").write_bytes(bytes(range(31)) + b"\r\n")
    try:
        anahtar_oku(kok)
        raise AssertionError("31 bayt ve CRLF kabul edildi")
    except MdormError as exc:
        assert "okunamadı" in exc.mesaj
    for tohum in range(25):
        govde = bytearray(hashlib.sha256(f"mdorm-maske-{tohum}".encode()).digest())
        if tohum == 0:
            govde[-1] = 0x0A
        elif tohum == 1:
            govde[-1] = 0x0D
        elif tohum == 2:
            govde[-1] = 0x20
        govde = bytes(govde)
        assert len(govde) == 32 and len(set(govde)) >= 8
        metin = govde.hex()
        if tohum == 4:
            metin = metin[:8] + " " + metin[8:]
        son = "\r\n" if tohum % 2 else "\n"
        (kok / "secrets" / "nexus-maske.key").write_text(metin + son, encoding="ascii")
        assert anahtar_oku(kok) == govde
        vkn, tckn, iban = sentetik_vkn(), sentetik_tckn(), sentetik_iban_tr()
        (klasor / "is_ortagi.csv").write_text(
            "Unvan,VKN,TCKN,IBAN\nSENTETİK Alfa," + vkn + "," + tckn + "," + iban + "\n",
            encoding="utf-8",
        )
        yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(kok / "esleme.json"), "--kurulum", str(kok))
        assert yuk.returncode == 0, yuk.stdout + yuk.stderr
        assert "yazilan\t0" not in yuk.stdout
        _yok(yuk.stdout + yuk.stderr + _dokum(), vkn, tckn, iban)


def test_b136_2_bolunmus_kod_ham_kalmaz(client, tmp_path):
    import base64

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    sol, sag = vkn[:5], vkn[5:]
    kod = vkn[:4] + "_" + vkn[4:7] + "A" + vkn[7:]
    b64 = base64.b64encode(vkn.encode()).decode()
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "kod.csv").write_text(
        "Aday,Ortak,Kod\n" + sol + "," + sag + "," + kod + "\nSENTETIK-1,ORTAK-1," + b64 + "\n",
        encoding="utf-8",
    )
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{"kod.csv":{"tur":"ortak_no","ayirac":",","kolonlar":{"Aday":"aday_ref","Ortak":"ortak_no","Kod":"kalite_kod"}}}}',
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 3, yuk.stdout + yuk.stderr
    _yok(yuk.stdout + yuk.stderr + _dokum(), vkn, kod, b64)
    with client.app.state.session_factory() as session:
        govdeler = session.execute(text("SELECT alanlar::text FROM nexus_satir")).scalars().all()
    import json
    for govde in govdeler:
        for deger in json.loads(govde).values():
            assert deger not in {sol, sag, vkn, kod, b64}


def test_b136_3_dosya_adi_basilmaz(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    vkn = sentetik_vkn()
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / f"{vkn}.csv").write_text("Unvan,VKN\nSENTETİK Alfa," + vkn + "\n", encoding="utf-8")
    bas = _komut(kok, "basliklar", "--kaynak", str(klasor))
    assert bas.returncode == 0, bas.stderr
    _yok(bas.stdout + bas.stderr, vkn)
    assert "dosya-1" in bas.stdout


def test_buyuk_hucre_temiz_hata(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "is_ortagi.csv").write_text("Unvan,VKN\n" + ("A" * 200000) + ",\n", encoding="utf-8")
    yuk = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(_esleme(kok)), "--kurulum", str(kok))
    assert yuk.returncode == 3
    assert "Traceback" not in yuk.stdout and "Traceback" not in yuk.stderr
    assert "Hücre okunamadı." in yuk.stdout


def test_unicode_rakam_ayni_belirtec():
    anahtar = bytes(range(32))
    vkn = sentetik_vkn()
    arap = "".join(chr(0x0660 + int(karakter)) for karakter in vkn)
    assert belirtec(anahtar, "vkn", vkn) == belirtec(anahtar, "vkn", arap)


def test_esleme_yol_gecisi_reddeder(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    esleme = tmp_path / "esleme.json"
    esleme.write_text('{"dosyalar":{"../disari.csv":{"tur":"malzeme","kolonlar":{"Kod":"malzeme_kod"}}}}', encoding="utf-8")
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 3
    assert "dışında" in yuk.stdout or "disinda" in yuk.stdout


def test_b137_1_mevru_kod_yuklenir(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    hesap = [
        "120.01.0001",
        "320.01.00001",
        "770.01.01.001",
        "600.01.001.0001",
        "120-01-001-01",
        "153_01_0001",
        "150.01.0001",
    ]
    malzeme = ["100000001", "9900000000017", "100000000000000001", "MLZ-2024-000123"]
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "hesap.csv").write_text("Kod\n" + "\n".join(hesap) + "\n", encoding="utf-8")
    (klasor / "malzeme.csv").write_text("Kod\n" + "\n".join(malzeme) + "\n", encoding="utf-8")
    (klasor / "ortak.csv").write_text(
        "Aday,Ortak\n120.01.0001,320.01.00001\n153_01_0001,150.01.0001\n",
        encoding="utf-8",
    )
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{'
        '"hesap.csv":{"tur":"hesap","ayirac":",","kolonlar":{"Kod":"hesap_kod"}},'
        '"malzeme.csv":{"tur":"malzeme","ayirac":",","kolonlar":{"Kod":"malzeme_kod"}},'
        '"ortak.csv":{"tur":"ortak_no","ayirac":",","kolonlar":{"Aday":"aday_ref","Ortak":"ortak_no"}}'
        "}}",
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 0, yuk.stdout + yuk.stderr
    assert "hata\t0" in yuk.stdout
    assert "yazilan\t0" not in yuk.stdout
    dokum = yuk.stdout + yuk.stderr + _dokum()
    _yok(dokum, *hesap, *malzeme)


def test_b137_2_tur_ham_kalmaz(client, tmp_path):
    import base64

    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    vkn = sentetik_vkn()
    sahte = "MASKE-" + vkn + "ab"
    b64 = base64.b64encode(vkn.encode()).decode().rstrip("=")
    url = base64.urlsafe_b64encode(vkn.encode()).decode().rstrip("=")
    b32 = base64.b32encode(vkn.encode()).decode().rstrip("=")
    yuzde = "".join(f"%{ord(karakter):02X}" for karakter in vkn)
    varlik = "".join(f"&#{ord(karakter)};" for karakter in vkn)
    iki = vkn[:4] + "AB" + vkn[4:]
    noktali = vkn[:5] + ";" + vkn[5:]
    roma = vkn[:3] + "IV" + vkn[3:7] + "IX" + vkn[7:]
    harf = "".join(karakter + "x" for karakter in vkn)
    sol, sag = vkn[:5], vkn[5:]
    satirlar = [
        "MLZ-1,hammadde",
        "MLZ-2," + sahte,
        "MLZ-3," + b64,
        "MLZ-4," + url,
        "MLZ-5," + b32,
        "MLZ-6," + yuzde,
        "MLZ-7," + varlik,
        "MLZ-8," + iki,
        "MLZ-9," + noktali,
        "MLZ-10," + roma,
        "MLZ-11," + harf,
        "MLZ-12," + sol,
        "MLZ-13," + sag,
    ]
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "malzeme.csv").write_text("Kod,Tur\n" + "\n".join(satirlar) + "\n", encoding="utf-8")
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{"malzeme.csv":{"tur":"malzeme","ayirac":",","kolonlar":{"Kod":"malzeme_kod","Tur":"tur"}}}}',
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 3, yuk.stdout + yuk.stderr
    assert "yazilan\t0" not in yuk.stdout
    birlesik = yuk.stdout + yuk.stderr + _dokum()
    _yok(birlesik, vkn, sahte, b64, url, b32, yuzde, varlik, iki, noktali, roma, harf, sol, sag)
    assert "hammadde" in _dokum()


def test_b137_2_maske_ham_girdi_taranir():
    from mdorm.nexus_maske import belirtec, ekran, gorunen, tasiyan_mi

    vkn = sentetik_vkn()
    sahte = "MASKE-" + vkn + "ab"
    assert tasiyan_mi(sahte)
    anahtar = bytes(range(32))
    token = gorunen(belirtec(anahtar, "vkn", vkn))
    assert ekran(token) == token
    assert tasiyan_mi(vkn[:4] + "AB" + vkn[4:])
    assert tasiyan_mi(vkn[:5] + ";" + vkn[5:])
    assert tasiyan_mi(vkn[:3] + "IV" + vkn[3:])
    assert tasiyan_mi("".join(f"%{ord(karakter):02X}" for karakter in vkn))
    assert tasiyan_mi("".join(f"&#{ord(karakter)};" for karakter in vkn))


def test_b137_2_base64_dosya_adi_basilmaz(client, tmp_path):
    import base64

    from mdorm.nexus_maske import tasiyan_mi

    vkn = sentetik_vkn()
    ad = base64.urlsafe_b64encode(vkn.encode()).decode().rstrip("=")
    assert "/" not in ad and tasiyan_mi(ad)
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / f"{ad}.csv").write_text("Unvan,VKN\nSENTETİK Alfa," + vkn + "\n", encoding="utf-8")
    bas = _komut(tmp_path, "basliklar", "--kaynak", str(klasor))
    assert bas.returncode == 0, bas.stderr
    assert ad not in bas.stdout + bas.stderr
    assert vkn not in bas.stdout + bas.stderr
    assert "dosya-1" in bas.stdout


def test_b137_3_kismi_yazildi_betige_duser(tmp_path):
    import shutil
    import stat
    from pathlib import Path

    kok = tmp_path / "kurulum"
    (kok / "secrets").mkdir(parents=True)
    (kok / "sir").mkdir()
    (kok / "sir" / "karar.bilet").write_text("bilet\n", encoding="ascii")
    (kok / "secrets" / "mdorm-dev.env").write_text(
        "\n".join(
            [
                "MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:yok@127.0.0.1:5432/mdorm_dev",
                "MDORM_DATABASE_URL_OWNER=postgresql+psycopg://mdorm_owner:yok@127.0.0.1:5432/mdorm_dev",
                "MDORM_ENV=DEV",
                "MDORM_PORT=8741",
                "",
            ]
        ),
        encoding="ascii",
    )
    exe = kok / ".venv" / "Scripts" / "python.exe"
    exe.parent.mkdir(parents=True)

    def _sap(cikis: int) -> None:
        if os.name != "nt":
            govde = "#!/bin/sh\n"
            if cikis == 3:
                govde += "printf '%s\\n' 'satir\t1' 'kuyruk\t0' 'hata\t1' 'kod\tRED\t1' 'yazilan\t1' 'parti\tPARTI138'\nexit 3\n"
            else:
                govde += "exit 1\n"
            exe.write_text(govde, encoding="ascii")
            exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
            return
        cs = kok / "sap.cs"
        if cikis == 3:
            cs.write_text(
                "class P { static int Main() { System.Console.WriteLine(\"satir\\t1\");"
                " System.Console.WriteLine(\"kuyruk\\t0\"); System.Console.WriteLine(\"hata\\t1\");"
                " System.Console.WriteLine(\"kod\\tRED\\t1\"); System.Console.WriteLine(\"yazilan\\t1\");"
                " System.Console.WriteLine(\"parti\\tPARTI138\"); return 3; } }\n",
                encoding="ascii",
            )
        else:
            cs.write_text("class P { static int Main() { return 1; } }\n", encoding="ascii")
        csc = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
        if not csc.is_file():
            csc = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe"
        derle = subprocess.run([str(csc), "/nologo", "/t:exe", f"/out:{exe}", str(cs)], capture_output=True, text=True, check=False)
        assert derle.returncode == 0, derle.stdout + derle.stderr

    _sap(3)
    betik = Path(__file__).resolve().parents[1] / "deploy" / "windows" / "Nexus-Aktar-MDORM.ps1"
    metin = betik.read_text(encoding="utf-8-sig")
    assert "kısmi yazıldı; geri almak için: geri-al --parti " in metin
    assert "UTF8Encoding($false)" in metin
    assert "[Console]::OutputEncoding" in metin
    assert "exit 3" in metin
    assert "&&" not in metin
    assert "LASTEXITCODE" not in metin
    if os.name == "nt":
        pwsh = shutil.which("powershell") or shutil.which("pwsh")
        assert pwsh, "powershell yok"
    else:
        pwsh = shutil.which("pwsh") or "/usr/bin/pwsh"
    done = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(betik), "-InstallRoot", str(kok), "-Islem", "yukle", "-Kaynak", str(tmp_path / "kaynak"), "-Esleme", str(tmp_path / "esleme.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 3, done.stdout + done.stderr
    assert "satir\t1" in done.stdout
    assert "kod\tRED\t1" in done.stdout
    assert "yazilan\t1" in done.stdout
    assert "parti\tPARTI138" in done.stdout
    assert done.stdout.count("kısmi yazıldı; geri almak için: geri-al --parti PARTI138") == 1
    assert "Nexus komutu kapandı" not in (done.stdout + done.stderr)
    _sap(1)
    eksik = subprocess.run(
        [pwsh, "-NoProfile", "-File", str(betik), "-InstallRoot", str(kok), "-Islem", "yukle", "-Kaynak", str(tmp_path / "kaynak"), "-Esleme", str(tmp_path / "esleme.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert eksik.returncode != 0
    assert "Nexus komutu kapandı" in (eksik.stdout + eksik.stderr)
    assert "kısmi yazıldı" not in (eksik.stdout + eksik.stderr)


def test_b137_kod_tavan_temiz(client, tmp_path):
    kok = kurulum_koku(tmp_path)
    _anahtar(kok)
    klasor = tmp_path / "hazir"
    klasor.mkdir()
    (klasor / "malzeme.csv").write_text("Kod\n" + ("A" * 5000) + "\n", encoding="utf-8")
    (klasor / "malzeme.jsonl").write_text('{"Kod":"' + ("B" * 5000) + '"}\n', encoding="utf-8")
    esleme = tmp_path / "esleme.json"
    esleme.write_text(
        '{"dosyalar":{"malzeme.csv":{"tur":"malzeme","ayirac":",","kolonlar":{"Kod":"malzeme_kod"}},'
        '"malzeme.jsonl":{"tur":"malzeme","kolonlar":{"Kod":"malzeme_kod"}}}}',
        encoding="utf-8",
    )
    yuk = _komut(kok, "yukle", "--kuru", "--kaynak", str(klasor), "--esleme", str(esleme), "--kurulum", str(kok))
    assert yuk.returncode == 3, yuk.stdout + yuk.stderr
    assert "Traceback" not in yuk.stdout and "Traceback" not in yuk.stderr
