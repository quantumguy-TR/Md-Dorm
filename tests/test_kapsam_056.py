"""0.1.56 kapsam delikleri. Boş kapsam görev ve liste görmez."""

import inspect
from pathlib import Path

from sqlalchemy import text
from ulid import ULID

from mdorm.scope import hukuk_tenant_visible, task_visible
from mdorm.security import Principal
from mdorm.validators import sentetik_vkn

ROOT = Path(__file__).resolve().parents[1]
MARK = "KAPSAMTARAMA9"
GET_ALLOW = {
    ("GET", "/kisi-bag"): "Öneri listesini yalnız grup geneli (tum/tum) kapsamlı ana veri birimi ya da KVKK sorumlusu açar; başkası 403 alır.",
    ("GET", "/maliyet-tasarim"): "Maliyet tasarımı kataloğu yalnız yapı tanımıdır; firma, kişi ya da tutar taşımaz, kapsam süzgeci gerekmez.",
    ("GET", "/urun-teknik"): "Ürün teknik bilgisi müşteriye verilen teknik bilgi ve güvenlik bilgi formlarından gelir; kişi ya da tutar taşımaz, kapsam süzgeci gerekmez.",
    ("GET", "/grup-sirket"): "Grup şirket listesini yalnız Veri Yönetimi açar; VKN gösterilmez (yalnız maskeli gerekçe), başkası 403 alır.",
    ("GET", "/risk"): "Karar bekleyen liste risk.bekleyenler içinde kapsam çiftleriyle süzülür; kapsam dışı kayıt dönmez.",
    ("GET", "/altin-isaret"): "Tüm aday listesi yalnız tüm kapsamlı Ana Veri Birimi'ne açılır (altin_isaret.onaylar); kapsamlı kullanıcı 403 alır.",
    ("GET", "/tur-duzelt"): "Kart türü düzeltme adayları yalnız tüm kapsamlı Ana Veri Birimi'ne açılır (tur_duzeltme.onaylar); gerçek kişi unvanı KVKK yetkisi yoksa gizlenir.",
    ("GET", "/dis-dogrulama"): "Yabancı doğrulama sonuçları yalnız tüm kapsamlı kullanıcıya açılır (dis_dogrulama.gorur: has_tum); kapsamlı kullanıcı 403 alır.",
    ("GET", "/kyb-aday"): "KYB unvan adayları yalnız tüm kapsamlı Ana Veri Birimi'ne açılır (kyb_aday.onaylar); kapsamlı kullanıcı 403 alır.",
    ("GET", "/risk/kyb"): "KYB sonuç listesi kyb.ekran içinde kapsam çiftleriyle süzülür; özet sayılar da yalnız görülen kayıtlardan çıkar.",
    ("GET", "/v1/health"): "Sağlık ucu kiracı kaydı taşımaz. Kapsam süzgeci bu uçta aranmaz.",
    ("GET", "/v1/gaps"): "Boşluk dizini sabit metindir. Kiracı kaydı yoktur.",
    ("GET", "/v1/katalog"): "Katalog özeti kaynak belgenin sayımıdır. Kiracı kartı taşımaz.",
    ("GET", "/v1/alan-kartlari"): "Alan kartı kataloğu kaynak belgeden gelir. Kiracı kartı taşımaz.",
    ("GET", "/v1/oznitelikler"): "Öznitelik tanım kataloğudur. Kiracı ana veri gövdesi taşımaz.",
    ("GET", "/v1/kural-aileleri"): "R1–R10 kural adları katalogdur. Kiracı kartı taşımaz.",
    ("GET", "/v1/olay-katalogu"): "Olay kataloğu kaynak listedir. Kiracı kartı taşımaz.",
    ("GET", "/v1/kci-kimlikleri"): "KCI kimlik kataloğudur. Kiracı kartı taşımaz.",
    ("GET", "/v1/parameters"): "Parametre sözlüğü kiracı kaydı değildir. Kapsam süzgeci aranmaz.",
    ("GET", "/v1/anaveri"): "Ana veri yol dizini tablo adı sayar. Kayıt gövdesi dönmez.",
    ("GET", "/v1/refdata/sectors"): "Sektör referansı ortak sözlüktür. Kiracı kaydı değildir.",
    ("GET", "/v1/refdata/firms"): "Firma referansı ortak sözlüktür. Kiracı kaydı değildir.",
    ("GET", "/v1/refdata/account-codes/parse"): "Hesap kodu ayrıştırması sözlüktür. Kiracı kartı taşımaz.",
    ("GET", "/v1/refdata/{list_code}"): "Yapılandırılabilir liste sözlüktür. Kiracı kartı taşımaz.",
    ("GET", "/v1/matches"): "Yalnız grup geneli eşik kararını döner (0077). Kiracı kaydı listelemez.",
    ("GET", "/v1/rulesets/current"): "Yayındaki kural kümesinin kimliğidir. Kiracı kartı taşımaz.",
    ("GET", "/v1/logo/read-rest/{name}"): "Logo okuma fikstürü adıyla açılır. Canlı kiracı kartı değildir.",
    ("GET", "/v1/taslak/sozlesme-entegrasyon/olay-esleme"): "Olay eşleme taslağı sabit listedir. Kiracı kartı taşımaz.",
    ("GET", "/v1/sozlesmeler/alan-esleme"): "Alan eşleme kataloğudur. Sözleşme gövdesi taşımaz.",
    ("GET", "/v1/identity/provider"): "Kimlik sağlayıcı durumu kayıtsızdır. Kiracı verisi yoktur.",
    ("GET", "/v1/kullanicilar"): "Kullanıcı yönetimi iş verisi değildir. Yazar bu ucu zaten göremez.",
    ("GET", "/v1/kullanicilar/gecici/{ticket}"): "Tek seferlik parola biletidir. İş kaydı listelemez.",
    ("GET", "/v1/audit/verify"): "Denetim zinciri doğrulamasıdır. Kiracı listesi değildir.",
    ("GET", "/v1/quality/trust"): "Güven özeti sabit sayaçtır. Kiracı kartı taşımaz.",
    ("GET", "/v1/integration-catalog"): "Entegrasyon kataloğu yazma kapısını anlatır. Kiracı kartı yoktur.",
    ("GET", "/v1/siem/export"): "SIEM aktarımı tam yetki ister. Kapsamsız yazar 403 alır, liste süzgeci ayrıdır.",
    ("GET", "/giris"): "Giriş sayfası kimliksiz açılır. Kiracı kaydı taşımaz.",
    ("GET", "/hesap/sifre"): "Parola değiştirme formu kayıt listelemez.",
    ("GET", "/aktarim/kodlar"): "Kod listesi ara tablosu bütün firmaların verisini taşır. Yalnız tüm kapsamlı ana veri birimi açar.",
    ("GET", "/aktarim/uretim/karar"): "Kod çakışması listesi firmalar arası malzeme adlarını taşır. Yalnız tüm kapsamlı ana veri birimi açar.",
    ("GET", "/aktarim/uretim"): "Üretim verisi geçiş özeti bütün firmaların sayılarını taşır. Yalnız tüm kapsamlı ana veri birimi açar.",
    ("GET", "/aktarim"): "Ara tablo bütün firmaların ham verisini taşır. Yalnız tüm kapsamlı ana veri birimi açar; kapsamı dar hesap 403 alır.",
    ("GET", "/kullanicilar"): "Kullanıcı yönetimi iş verisi değildir. Yazar bu sayfayı görmez.",
    ("GET", "/kullanicilar/gecici/{ticket}"): "Tek seferlik parola sayfası iş kaydı listelemez.",
    ("GET", "/bosluklar"): "Eksik konu dizini sabit metindir. Kiracı kaydı yoktur.",
    ("GET", "/denetim"): "Zincir doğrulama özeti kiracı kartı taşımaz.",
    ("GET", "/yasam"): "Saklama formu kayıt listesi değildir. Kiracı kartı bu sayfada dökülmez.",
    ("GET", "/islevler"): "GTIN ve başvuru formu kiracı listesi değildir.",
    ("GET", "/karar"): "Karar deneme formu kayıt listesi değildir.",
    ("GET", "/kurallar/yeni"): "Yeni kural formu mevcut kart listelemez.",
    ("GET", "/partiler/yeni"): "Taraf formu referans sözlüğü taşır, kiracı kartı listelemez.",
    ("GET", "/openapi.json"): "Şema belgesi kiracı kaydı taşımaz. Kapsam süzgeci bu belgede aranmaz.",
    ("GET", "/belgeler"): "API belgesi kiracı kaydı taşımaz. Kapsam süzgeci bu belgede aranmaz.",
    ("GET", "/docs"): "Belge kısayolu kiracı kaydı taşımaz. Kapsam süzgeci bu belgede aranmaz.",
    ("GET", "/kurallar/{rule_id}"): "Kural kartı kiracı ana verisi değildir. Onay kuyruğu kapsamı ayrıca süzer.",
}


def _cookie(response) -> str:
    return response.headers["set-cookie"].split(";", 1)[0].split("=", 1)[1]


def _login(client, username, password="parola-kapsam-1"):
    response = client.post("/v1/giris", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    client.cookies.clear()
    client.cookies.set("mdorm_oturum", _cookie(response))
    return response.json()


def _user(client, name, role, sektor="", firma=""):
    from mdorm.hesap import assign_scope, create_user

    actor = Principal("yonetici-test", "POZ-BT-01", "yonetici-test", ("BT_YONETICISI",), (), ())
    with client.app.state.session_factory() as session:
        user_id = create_user(session, name, "parola-kapsam-1", role, must_change=False)
        session.commit()
        if sektor:
            assign_scope(session, actor, user_id, sektor, firma, "test")
    return user_id


def _headers(csrf):
    return {"X-CSRF-Token": csrf, "Idempotency-Key": str(ULID())}


def _names(func, depth=0, seen=None):
    seen = seen or set()
    if not inspect.isfunction(func) or id(func) in seen or depth > 6:
        return set()
    seen.add(id(func))
    found = set(func.__code__.co_names)
    for name in list(found):
        target = func.__globals__.get(name)
        if inspect.isfunction(target):
            found |= _names(target, depth + 1, seen)
    return found


def _get_routes(app):
    def walk(route):
        if type(route).__name__ == "_IncludedRouter":
            for child in route.original_router.routes:
                yield from walk(child)
            return
        methods = getattr(route, "methods", None) or set()
        endpoint = getattr(route, "endpoint", None)
        path = getattr(route, "path", None)
        if path and endpoint and "GET" in methods and not path.startswith(("/static", "/api", "/dev-oidc")):
            yield path, inspect.unwrap(endpoint)

    for route in app.routes:
        yield from walk(route)


def test_bos_onayci_kuyruk_ve_karar_gormez(client):
    _user(client, "yazar.dolu", "yazar", "04", "702")
    _user(client, "onay.bos", "onaylayici")
    _user(client, "onay.dolu", "onaylayici", "04", "702")
    writer = _login(client, "yazar.dolu")
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": "Kuyruk Sanayi Limited Şirketi",
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=_headers(writer["csrf"]),
    )
    assert opened.status_code == 201, opened.text
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=_headers(writer["csrf"])).json()["gorev"]
    empty = _login(client, "onay.bos")
    page = client.get("/onay")
    assert "Kuyruk Sanayi" not in page.text
    denied = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "bos kapsam"},
        headers=_headers(empty["csrf"]),
    )
    assert denied.status_code == 404
    home = client.get("/")
    assert "Kuyruk Sanayi" not in home.text
    approver = _login(client, "onay.dolu")
    approved = client.post(
        f"/v1/approvals/{task}/decision",
        json={"decision": "ONAY", "reason": "dolu kapsam"},
        headers=_headers(approver["csrf"]),
    )
    assert approved.status_code == 200, approved.text
    row = {"subject_type": "change_request", "required_role": "ANA_VERI_BIRIMI", "payload": {"scope_sektor": ["04"], "scope_firma": ["702"]}}
    bare = Principal("u", "POZ", "bos", ("ANA_VERI_BIRIMI",), (), ())
    assert task_visible(bare, row) is False


def test_siem_tam_yetki_ve_akran_bt_ve_cli(client, tmp_path):
    from mdorm.cli import _kullanici_ekle

    _user(client, "okur.dar", "is_okuma", "04", "702")
    _user(client, "denetim.tam", "is_okuma", "tum", "tum")
    _user(client, "bt.bir", "bt")
    _user(client, "bt.iki", "bt")
    limited = _login(client, "okur.dar")
    blocked = client.get("/v1/siem/export")
    assert blocked.status_code == 403
    wide = _login(client, "denetim.tam")
    assert client.get("/v1/siem/export").status_code == 200
    admin = _login(client, "bt.bir")
    assert client.get("/v1/siem/export").status_code == 200
    peer = next(item["id"] for item in client.get("/v1/kullanicilar").json()["items"] if item["username"] == "bt.iki")
    changed = client.post(f"/v1/kullanicilar/{peer}/rol", json={"rol": "yazar"}, headers={"X-CSRF-Token": admin["csrf"]})
    assert changed.status_code == 403
    assert _kullanici_ekle("cli.bt", "bt", "04", "702", str(tmp_path / "olmamali.txt")) == 2
    assert not (tmp_path / "olmamali.txt").exists()
    with client.app.state.session_factory() as session:
        left = session.execute(text("SELECT count(*) FROM app_user WHERE username = 'cli.bt'")).scalar()
    assert left == 0
    assert limited["roller"] == ["IC_DENETIM"] and wide["roller"] == ["IC_DENETIM"]


def test_hukuk_ekseni_caprazlanmaz():
    crossed = Principal("h", "POZ", "hukuk", ("HUKUK",), (), (), kapsam=(("04", "702"), ("01", "701")))
    assert hukuk_tenant_visible(crossed, ["04"], ["702"]) is True
    assert hukuk_tenant_visible(crossed, ["04"], ["701"]) is False
    assert hukuk_tenant_visible(crossed, ["01"], ["702"]) is False
    empty = Principal("h", "POZ", "bos", ("HUKUK",), (), ())
    assert hukuk_tenant_visible(empty, ["04"], ["702"]) is False


def test_get_uclari_kapsam_suzer_veya_izinli(client):
    from tests.test_milestone import bearer

    sku = client.post(
        "/v1/products/sku",
        json={"product_code": MARK, "packaging_code": "PK", "title": MARK, "valid_from": "2026-01-01", "scope_firma": ["702"], "scope_sektor": ["04"]},
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert sku.status_code == 201, sku.text
    client.post(f"/v1/products/sku/{sku.json()['sku_id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    place = client.post("/v1/locations", json={"code": MARK, "city": "Sentetik", "district": "Sentetik"}, headers=bearer(client, "POZ-MDM-UZMAN-01"))
    assert place.status_code == 201, place.text
    client.post(f"/v1/anaveri/lokasyonlar/{place.json()['id']}/onayla", headers=bearer(client, "POZ-MDM-KONTROL-01"))
    opened = client.post(
        "/v1/change-requests",
        json={
            "entity_type": "party",
            "change_type": 2,
            "channel": "UYGULAMA",
            "source": "KULLANICI",
            "payload": {
                "party_type": "TUZEL",
                "title_raw": MARK,
                "country": "TR",
                "data_class": "IC",
                "scope_firma": ["702"],
                "scope_sektor": ["04"],
                "identifiers": [{"id_type": "VKN", "id_value": sentetik_vkn(), "country": "TR"}],
                "valid_from": "2026-01-01",
            },
        },
        headers=bearer(client, "POZ-MDM-UZMAN-01"),
    )
    assert opened.status_code == 201, opened.text
    task = client.post(f"/v1/change-requests/{opened.json()['id']}/submit", headers=bearer(client, "POZ-MDM-UZMAN-01")).json()["gorev"]
    client.post(f"/v1/approvals/{task}/decision", json={"decision": "ONAY", "reason": "tarama kaydi"}, headers=bearer(client, "POZ-MDM-KONTROL-01"))
    _user(client, "yazar.tarama", "yazar")
    _login(client, "yazar.tarama")
    markers = (
        "scope_sql",
        "scope_matches",
        "can_see",
        "principal_pairs",
        "search_parties",
        "list_products",
        "list_locations",
        "list_org_units",
        "list_customer_packs",
        "list_master",
        "overdue",
    )
    missing = []
    leaked = []
    seen = set()
    for path, endpoint in _get_routes(client.app):
        key = ("GET", path)
        if key in seen:
            continue
        seen.add(key)
        filters = bool(_names(endpoint) & set(markers))
        if not filters and len(GET_ALLOW.get(key, "")) < 40:
            missing.append(f"GET {path}")
        url = path
        for token, value in (
            ("{ticket}", "yok"),
            ("{party_id}", "yok"),
            ("{id}", "yok"),
            ("{row_id}", "yok"),
            ("{code}", "yok"),
            ("{contract_id}", "yok"),
            ("{sku_id}", "yok"),
            ("{unit_id}", "yok"),
            ("{rule_id}", "yok"),
            ("{task_id}", "yok"),
        ):
            url = url.replace(token, value)
        if "{" in url:
            continue
        response = client.get(url)
        if MARK in response.text and key not in GET_ALLOW:
            leaked.append(f"GET {path} {response.status_code}")
    assert missing == [], "\n".join(missing)
    assert leaked == [], leaked
