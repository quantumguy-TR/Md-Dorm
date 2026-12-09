"""0.1.53 güvenlik kapanışları."""

import datetime
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID
from sqlalchemy import text

from mdorm.hesap import check_password
from mdorm.scope import can_see
from mdorm.security import Principal
from mdorm.tls import pfx_ayikla

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = ROOT / "deploy" / "windows"


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _login(client, username, password):
    response = client.post("/v1/giris", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _user(client, name, role, must_change=False):
    from mdorm.hesap import create_user

    with client.app.state.session_factory() as session:
        create_user(session, name, "parola-guvenli-1", role, must_change=must_change)
        session.commit()


def test_ui_parola_zorunlu_ve_oturum_dusurme(client):
    _user(client, "zorunlu.bt", "bt", must_change=True)
    page = client.post("/giris/parola", data={"username": "zorunlu.bt", "password": "parola-guvenli-1"}, follow_redirects=False)
    assert page.status_code == 303 and page.headers["location"] == "/hesap/sifre"
    client.cookies.set("mdorm_oturum", _cookie(page))
    home = client.get("/", follow_redirects=False)
    assert home.status_code == 303 and home.headers["location"] == "/hesap/sifre"
    users = client.get("/kullanicilar", follow_redirects=False)
    assert users.status_code == 303 and users.headers["location"] == "/hesap/sifre"
    data = client.get("/v1/locations")
    assert data.status_code == 403 and data.json()["kod"] == "SIFRE_DEGISTIR"
    form = client.get("/hesap/sifre")
    assert form.status_code == 200 and "Parolayı değiştirin" in form.text
    client.cookies.clear()
    first = client.post("/v1/giris", json={"username": "zorunlu.bt", "password": "parola-guvenli-1"})
    second = client.post("/v1/giris", json={"username": "zorunlu.bt", "password": "parola-guvenli-1"})
    cookie_a = _cookie(first)
    cookie_b = _cookie(second)
    csrf_b = second.json()["csrf"]
    client.cookies.set("mdorm_oturum", cookie_b)
    same = client.post("/v1/hesap/sifre", json={"password": "parola-guvenli-1"}, headers={"X-CSRF-Token": csrf_b})
    assert same.status_code == 422
    short = client.post("/v1/hesap/sifre", json={"password": "kisa"}, headers={"X-CSRF-Token": csrf_b})
    assert short.status_code == 422
    changed = client.post("/v1/hesap/sifre", json={"password": "yeni-parola-99"}, headers={"X-CSRF-Token": csrf_b})
    assert changed.status_code == 200
    client.cookies.set("mdorm_oturum", cookie_a)
    assert client.get("/v1/kullanicilar").status_code == 401
    client.cookies.set("mdorm_oturum", cookie_b)
    assert client.get("/v1/kullanicilar").status_code == 200
    bare = client.post("/cikis", follow_redirects=False)
    assert bare.status_code == 403
    screen = client.get("/kullanicilar")
    csrf = screen.text.split('name="csrf" value="', 1)[1].split('"', 1)[0]
    out = client.post("/cikis", data={"csrf": csrf}, follow_redirects=False)
    assert out.status_code == 303


def test_kilit_bilinmeyen_ayni_ve_bt_yetkisi(client, monkeypatch):
    _user(client, "kilit.iki", "yazar", must_change=False)
    calls = {"n": 0}
    real = check_password

    def _spy(password, hashed):
        calls["n"] += 1
        return real(password, hashed)

    monkeypatch.setattr("mdorm.hesap.check_password", _spy)
    unknown = client.post("/v1/giris", json={"username": "yok.kullanici", "password": "yanlis-parola-1"})
    assert calls["n"] >= 1
    for _ in range(5):
        failed = client.post("/v1/giris", json={"username": "kilit.iki", "password": "yanlis-parola-1"})
        assert failed.status_code == 401 and failed.json()["kod"] == "GIRIS"
    locked = client.post("/v1/giris", json={"username": "kilit.iki", "password": "parola-guvenli-1"})
    assert locked.status_code == 401 and locked.json() == unknown.json()
    with client.app.state.session_factory() as session:
        actions = session.execute(text("SELECT action FROM login_audit WHERE username = 'kilit.iki'")).scalars().all()
    assert "KILIT" in actions
    _user(client, "bt.iki", "bt", must_change=False)
    _user(client, "yazar.uc", "yazar", must_change=False)
    admin = _login(client, "bt.iki", "parola-guvenli-1")
    opened = client.post(
        "/v1/kullanicilar",
        json={"username": "ikinci.bt", "password": "gecici-parola", "rol": "bt"},
        headers={"X-CSRF-Token": admin["csrf"]},
    )
    assert opened.status_code == 403
    listed = client.get("/v1/kullanicilar").json()["items"]
    own = next(item["id"] for item in listed if item["username"] == "bt.iki")
    target = next(item["id"] for item in listed if item["username"] == "yazar.uc")
    self_role = client.post(f"/v1/kullanicilar/{own}/rol", json={"rol": "yazar"}, headers={"X-CSRF-Token": admin["csrf"]})
    promoted = client.post(f"/v1/kullanicilar/{target}/rol", json={"rol": "bt"}, headers={"X-CSRF-Token": admin["csrf"]})
    assert self_role.status_code == 403 and promoted.status_code == 403
    kept = client.post(f"/v1/kullanicilar/{target}/rol", json={"rol": "onaylayici"}, headers={"X-CSRF-Token": admin["csrf"]})
    assert kept.status_code == 422 and kept.json()["kod"] == "GOREV"
    admin_cookie = client.cookies.get("mdorm_oturum")
    _login(client, "yazar.uc", "parola-guvenli-1")
    writer_cookie = client.cookies.get("mdorm_oturum")
    client.cookies.set("mdorm_oturum", admin_cookie)
    reset = client.post(f"/v1/kullanicilar/{target}/sifre-sifirla", headers={"X-CSRF-Token": admin["csrf"]})
    revealed = client.get(f"/v1/kullanicilar/gecici/{reset.json()['bilet']}")
    assert reset.status_code == 200 and revealed.status_code == 200 and revealed.json()["gecici"]
    client.cookies.set("mdorm_oturum", writer_cookie)
    assert client.get("/v1/locations").status_code == 401
    with client.app.state.session_factory() as session:
        yetki = session.execute(text("SELECT count(*) FROM login_audit WHERE action = 'YETKI'")).scalar()
    assert yetki >= 3


def test_bos_kapsam_ve_ag_kapilari(client):
    empty = Principal("u", "POZ", "bos", ("ANA_VERI_BIRIMI",), (), (), "")
    wide = Principal("u", "POZ", "tum", ("ANA_VERI_BIRIMI",), ("tum",), ("tum",), "")
    assert can_see(empty, ["04"], ["702"]) is False
    assert can_see(wide, ["04"], ["702"]) is True
    _user(client, "onay.bos", "onaylayici", must_change=False)
    body = _login(client, "onay.bos", "parola-guvenli-1")
    assert client.get("/v1/parties").json()["items"] == []
    client.cookies.clear()
    client.app.state.settings.network_open = True
    health = client.get("/v1/health")
    assert health.json() == {"durum": "hazir"}
    client.cookies.set("mdorm_oturum", _cookie(client.post("/v1/giris", json={"username": "onay.bos", "password": "parola-guvenli-1"})))
    full = client.get("/v1/health")
    assert full.json()["durum"] == "hazir" and "surum" in full.json()
    client.cookies.clear()
    for path in ("/belgeler", "/docs", "/openapi.json"):
        closed = client.get(path)
        assert closed.status_code == 401
    query = client.get("/api/v1/taraf/sirketler?sayfa=abc")
    assert query.status_code == 401 and query.json()["kod"] == "OTURUM_YOK"
    client.app.state.settings.https_enabled = True
    client.app.state.settings.network_open = False
    headers = client.get("/v1/health").headers
    assert headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert body["roller"] == ["ANA_VERI_BIRIMI"]


def test_pfx_aga_ve_geri_al(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mdorm.sirket")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    blob = pkcs12.serialize_key_and_certificates(b"mdorm", key, cert, None, BestAvailableEncryption(b"pfx-sifre-1234"))
    pfx = tmp_path / "kurum.pfx"
    pfx.write_bytes(blob)
    crt = tmp_path / "mdorm.crt"
    pem = tmp_path / "mdorm.key"
    pfx_ayikla(pfx, crt, pem, "pfx-sifre-1234")
    assert "BEGIN CERTIFICATE" in crt.read_text(encoding="utf-8")
    assert "PRIVATE KEY" in pem.read_text(encoding="utf-8")
    aga = (WINDOWS / "AgaAc-MDORM.ps1").read_text(encoding="utf-8")
    assert "[Parameter(Mandatory = $true)][string]$Program" in aga
    assert ".venv\\Scripts\\python.exe" in aga
    assert "Sistem Python'u reddedildi" in aga
    assert "Get-Command python" not in aga
    sertifika = (WINDOWS / "Sertifika-MDORM.ps1").read_text(encoding="utf-8")
    assert "pfx-ayikla" in sertifika
    geri = (WINDOWS / "GeriAl-Yerinde.ps1").read_text(encoding="utf-8")
    ortak = (WINDOWS / "Mdrm-Ortak.ps1").read_text(encoding="utf-8")
    assert "finally" in geri
    assert "mdorm.gerial" in geri
    assert "Remove-MdrmPlainDump" in geri
    assert "Remove-Item -LiteralPath $plain" in ortak
    assert "(F)" in ortak
    assert "Baslat-MDORM.ps1" not in geri
