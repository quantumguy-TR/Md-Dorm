"""Yerel giriş, CSRF, kilit, rol, dört göz ve ağa açma kapısı."""

from pathlib import Path

import pytest
from ulid import ULID

from mdorm.ag import plan_ag_ac
from mdorm.config import Settings
from mdorm.errors import ConfigError, MdormError
from mdorm.kimlik import EntraOidc
from mdorm.roots import app_runtime_env
from mdorm.security import fixture_by_position
from mdorm.tls import yaz_kendinden_imzali
from mdorm.yerinde import ONAY_METNI

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = ROOT / "deploy" / "windows"


def _cookie(response) -> str:
    raw = response.headers["set-cookie"]
    return raw.split(";", 1)[0].split("=", 1)[1]


def _login(client, username, password):
    response = client.post("/v1/giris", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _manifest():
    return {
        "yerinde_yukseltme": True,
        "yerinde_onay": ONAY_METNI,
        "port": 8741,
        "veritabani": "mdorm_dev",
        "kok": r"C:\Operator\MDORM-STAGE\kurulum",
        "yerinde_prova_sha": "a" * 64,
    }


def test_giris_csrf_kilit_ve_rol(client):
    from mdorm.hesap import assign_scope, create_user
    from mdorm.security import Principal

    with client.app.state.session_factory() as session:
        writer_id = create_user(session, "yazar.bir", "parola-yazar-1", "yazar", must_change=False)
        create_user(session, "okur.bir", "parola-okur-12", "is_okuma", must_change=False)
        create_user(session, "bt.bir", "parola-bt-1234", "bt", must_change=False)
        create_user(session, "kilit.bir", "parola-kilit-1", "yazar", must_change=False)
        kvkk_id = create_user(session, "kvkk.bir", "parola-kvkk-1234", "kvkk", must_change=False)
        session.commit()
        assign_scope(session, Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ()), writer_id, "04", "702", "test")
    anon = client.get("/v1/locations")
    assert anon.status_code == 401
    page = client.get("/kullanicilar", follow_redirects=False)
    assert page.status_code in {302, 303}
    body = _login(client, "yazar.bir", "parola-yazar-1")
    assert body["roller"] == ["VERI_SORUMLUSU"]
    blocked = client.post(
        "/v1/locations",
        json={"code": "L1", "city": "İstanbul", "district": "Kadıköy"},
        headers={"Idempotency-Key": str(ULID())},
    )
    assert blocked.status_code == 403 and blocked.json()["kod"] == "CSRF"
    created = client.post(
        "/v1/locations",
        json={"code": "L1", "city": "İstanbul", "district": "Kadıköy"},
        headers={"Idempotency-Key": str(ULID()), "X-CSRF-Token": body["csrf"]},
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    reader = _login(client, "okur.bir", "parola-okur-12")
    assert reader["roller"] == ["IC_DENETIM"]
    seen = client.get("/v1/locations")
    assert seen.status_code == 200
    denied = client.post(
        "/v1/locations",
        json={"code": "L2", "city": "İstanbul", "district": "Kadıköy"},
        headers={"Idempotency-Key": str(ULID()), "X-CSRF-Token": reader["csrf"]},
    )
    assert denied.status_code == 403
    client.cookies.clear()
    for _ in range(5):
        failed = client.post("/v1/giris", json={"username": "kilit.bir", "password": "yanlis-parola"})
        assert failed.status_code == 401
    locked = client.post("/v1/giris", json={"username": "kilit.bir", "password": "parola-kilit-1"})
    assert locked.status_code == 401 and locked.json()["kod"] == "GIRIS"
    with client.app.state.session_factory() as session:
        actions = session.execute(
            __import__("sqlalchemy").text("SELECT action FROM login_audit WHERE username = 'kilit.bir'")
        ).scalars().all()
    assert "BASARISIZ" in actions and "KILIT" in actions
    client.cookies.clear()
    admin = _login(client, "bt.bir", "parola-bt-1234")
    added = client.post(
        "/v1/kullanicilar",
        json={"username": "yeni.yazar", "rol": "onaylayici", "teslim_alan": kvkk_id},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert added.status_code == 201, added.text
    listed = client.get("/v1/kullanicilar")
    assert any(item["username"] == "yeni.yazar" and item["roles"] == ["ANA_VERI_BIRIMI"] for item in listed.json()["items"])
    screen = client.get("/kullanicilar")
    assert screen.status_code == 200 and "Kullanıcı ekle" in screen.text


def test_dort_goz_giris_yapan_kullanici(client):
    from mdorm.hesap import assign_scope, create_user

    with client.app.state.session_factory() as session:
        from mdorm.security import Principal

        writer_id = create_user(session, "yazar.iki", "parola-yazar-2", "yazar", must_change=False)
        approver_id = create_user(session, "onay.iki", "parola-onay-12", "onaylayici", must_change=False)
        session.commit()
        actor = Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ())
        assign_scope(session, actor, writer_id, "tum", "tum", "test")
        assign_scope(session, actor, approver_id, "tum", "tum", "test")
    writer = _login(client, "yazar.iki", "parola-yazar-2")
    created = client.post(
        "/v1/locations",
        json={"code": "L3", "city": "Ankara", "district": "Çankaya"},
        headers={"Idempotency-Key": str(ULID()), "X-CSRF-Token": writer["csrf"]},
    )
    assert created.status_code == 201, created.text
    location_id = created.json()["id"]
    own = client.post(
        f"/v1/anaveri/lokasyonlar/{location_id}/onayla",
        headers={"Idempotency-Key": str(ULID()), "X-CSRF-Token": writer["csrf"]},
    )
    assert own.status_code == 403 and own.json()["kod"] == "DORT_GOZ"
    client.cookies.clear()
    approver = _login(client, "onay.iki", "parola-onay-12")
    approved = client.post(
        f"/v1/anaveri/lokasyonlar/{location_id}/onayla",
        headers={"Idempotency-Key": str(ULID()), "X-CSRF-Token": approver["csrf"]},
    )
    assert approved.status_code == 200 and approved.json()["status"] == "ONAYLI"


def test_ilk_parola_degisir_ve_agda_baslik_kapali(client, tmp_path):
    from mdorm.cli import _ilk_yonetici

    target = tmp_path / "ilk-yonetici.txt"
    assert _ilk_yonetici("ilk.bt", str(target)) == 0
    password = target.read_text(encoding="utf-8").strip()
    from mdorm.dosya_acl import access_is_private

    assert access_is_private(target)
    first = _login(client, "ilk.bt", password)
    assert first["sifre_degistir"] is True
    blocked = client.get("/v1/kullanicilar")
    assert blocked.status_code == 403 and blocked.json()["kod"] == "SIFRE_DEGISTIR"
    changed = client.post("/v1/hesap/sifre", json={"password": "yeni-parola-12"}, headers={"X-CSRF-Token": first["csrf"]})
    assert changed.status_code == 200
    client.cookies.clear()
    _login(client, "ilk.bt", "yeni-parola-12")
    assert client.get("/v1/kullanicilar").status_code == 200
    client.app.state.settings.network_open = True
    token = client.app.state.tokens.issue(fixture_by_position("POZ-MDM-UZMAN-01"), "csrf")
    closed = client.get("/v1/locations", headers={"Authorization": f"Bearer {token}"})
    assert closed.status_code == 401
    client.app.state.settings.network_open = False


def test_parola_dosyasi_varken_hesap_yoksa_dosya_durur(client, tmp_path, capsys):
    from mdorm.cli import _ilk_yonetici

    target = tmp_path / "ilk-yonetici.txt"
    target.write_text("Kayitli-Parola-99\n", encoding="utf-8")
    before = target.read_bytes()
    assert _ilk_yonetici("dosya.var", str(target)) == 0
    out = capsys.readouterr().out
    assert target.read_bytes() == before
    assert "Kayitli-Parola-99" not in out
    assert "yazildi" in out
    body = _login(client, "dosya.var", "Kayitli-Parola-99")
    assert body["sifre_degistir"] is True


def test_ikinci_ilk_yonetici_dosyaya_ve_hesaba_dokunmaz(client, tmp_path, capsys):
    from mdorm.cli import _ilk_yonetici

    target = tmp_path / "ilk-yonetici.txt"
    assert _ilk_yonetici("ilk.ikinci", str(target)) == 0
    capsys.readouterr()
    before = target.read_bytes()
    password = before.decode("utf-8").strip()
    again = _ilk_yonetici("ilk.ikinci", str(target))
    captured = capsys.readouterr().out
    assert again == 2
    assert target.read_bytes() == before
    assert "sifre-sifirla" in captured
    assert password not in captured
    first = _login(client, "ilk.ikinci", password)
    assert first["sifre_degistir"] is True
    manifest = _manifest()
    closed = plan_ag_ac(manifest, "192.0.2.3", "192.0.2.4/16", kimlik=True, https=False, program=r"C:\mdorm\python.exe")
    assert closed["uygun"] is False and "KAPALI" in closed["neden"]
    wildcard = plan_ag_ac(manifest, "0.0.0.0", "LocalSubnet", kimlik=True, https=True, program=r"C:\mdorm\python.exe")
    assert wildcard["uygun"] is False and "SIFIR_AG" in wildcard["neden"]
    opened = plan_ag_ac(manifest, "192.0.2.3", "192.0.2.4/16", kimlik=True, https=True, program=r"C:\mdorm\python.exe", sifir_ag=False)
    assert opened["uygun"] is True
    assert opened["kural"] == "MDORM-8741-SirketAgi"
    assert opened["profil"] == ["Domain", "Private"]
    assert opened["public"] is False
    source = {"MDORM_DATABASE_URL": "postgresql+psycopg://mdorm_app:gizli@127.0.0.1:55432/mdorm_dev", "MDORM_ENV": "DEV"}
    bare = app_runtime_env(source, "mdorm_dev", 8741, 55432, manifest, manifest["kok"])
    assert bare["uygun"] is True and bare["env"]["MDORM_HOST"] == "127.0.0.1"
    refused = dict(manifest)
    refused["ag"] = {"acik": True, "dinleme": "192.0.2.3", "izinli_ag": ["192.0.2.4/16"], "kimlik": "mdm", "https": False, "program": r"C:\mdorm\python.exe"}
    assert app_runtime_env(source, "mdorm_dev", 8741, 55432, refused, manifest["kok"])["uygun"] is False
    allowed = dict(manifest)
    allowed["ag"] = {
        "acik": True,
        "dinleme": "192.0.2.3",
        "izinli_ag": ["192.0.2.4/16"],
        "kimlik": "mdm",
        "https": True,
        "program": r"C:\mdorm\python.exe",
        "sertifika": r"C:\Operator\MDORM-STAGE\secrets\mdorm.crt",
        "anahtar": r"C:\Operator\MDORM-STAGE\secrets\mdorm.key",
    }
    env = app_runtime_env(source, "mdorm_dev", 8741, 55432, allowed, manifest["kok"])
    assert env["uygun"] is True
    assert env["env"]["MDORM_HOST"] == "192.0.2.3"
    assert env["env"]["MDORM_NETWORK_OPEN"] == "1"
    assert env["env"]["MDORM_ALLOW_SYNTHETIC_OIDC"] == "0"
    with pytest.raises(ConfigError):
        Settings(
            env="DEV",
            host="192.0.2.3",
            port=8741,
            database_url="postgresql+psycopg://mdorm_app:gizli@127.0.0.1:55432/mdorm_dev",
            auth_local=True,
            network_open=True,
            https_enabled=False,
            bind_non_loopback=True,
        )


def test_sertifika_ve_entra_yer_tutucu(tmp_path):
    cert = tmp_path / "mdorm.crt"
    key = tmp_path / "mdorm.key"
    yaz_kendinden_imzali(cert, key, "mdorm.sirket", "192.0.2.3")
    text = cert.read_text(encoding="utf-8")
    assert "BEGIN CERTIFICATE" in text
    from mdorm.dosya_acl import access_is_private

    assert access_is_private(key)
    with pytest.raises(MdormError):
        EntraOidc().dogrula("kullanici")


def test_firewall_ve_ilk_yonetici_betikleri():
    firewall = (WINDOWS / "GuvenlikDuvari-MDORM.ps1").read_text(encoding="utf-8")
    assert firewall.count("MDORM-8741-SirketAgi") >= 2
    assert "New-NetFirewallRule" in firewall
    assert "-LocalPort $Port" in firewall
    assert "Izole kokte gercek guvenlik duvari kurali eklenmez." in firewall
    assert firewall.index("Izole kokte gercek guvenlik duvari kurali eklenmez.") < firewall.index("New-NetFirewallRule")
    assert "Remove-NetFirewallRule -DisplayName $Kural" in firewall
    assert "Domain,Private" in firewall
    assert "Public" not in firewall
    assert "RemoteAddress $IzinliAg" in firewall
    assert "-Program $Program" in firewall
    assert "firewall-onceki.txt" in firewall and "firewall-sonraki.txt" in firewall
    ilk = (WINDOWS / "Ilk-Yonetici.ps1").read_text(encoding="utf-8")
    assert "Write-Output $password" not in ilk
    assert "ilk-yonetici.txt" in ilk
    assert "Protect-MdrmPrivateFile" in ilk
    ortak = (WINDOWS / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "S-1-5-18" in ortak and "S-1-5-32-544" in ortak
    assert "icacls.exe" in ortak
    aga = (WINDOWS / "AgaAc-MDORM.ps1").read_text(encoding="utf-8")
    assert "GuvenlikDuvari-MDORM.ps1" in aga
    assert "-Port ([int]$manifest.port)" in aga
    assert "kimlik dogrulama ve HTTPS olmadan kapali" in aga
    sertifika = (WINDOWS / "Sertifika-MDORM.ps1").read_text(encoding="utf-8")
    assert "certutil" not in sertifika.lower()
    assert "registry" not in sertifika.lower()
    assert "SertifikaPfx" in sertifika
