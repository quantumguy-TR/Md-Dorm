"""Türkçe arayüz: öneri, ayrı onay, kural, karar."""

import re

from mdorm.validators import sentetik_vkn


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, html[:500]
    return match.group(1)


def _idem(html: str, index: int = 0) -> str:
    found = re.findall(r'name="idem" value="([^"]+)"', html)
    assert found, html[:500]
    return found[index]


def test_arayuz_altin_kayit_ve_kural(client):
    page = client.get("/giris")
    assert page.status_code == 200
    assert "Pozisyonla girin" in page.text
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"}, follow_redirects=False)
    form = client.get("/partiler/yeni")
    assert form.status_code == 200
    csrf = _csrf(form.text)
    saved = client.post(
        "/partiler/yeni",
        data={
            "csrf": csrf,
            "title_raw": "Arayüz Sanayi ve Ticaret Limited Şirketi",
            "party_type": "TUZEL",
            "id_type": "VKN",
            "id_value": sentetik_vkn(),
            "country": "TR",
            "data_class": "IC",
            "firma": "702",
            "sektor": "04",
            "valid_from": "2026-11-08",
            "channel": "UYGULAMA",
            "idem": _idem(form.text),
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303, saved.headers
    client.post("/cikis", data={"csrf": csrf}, follow_redirects=False)
    client.post("/giris", data={"position_code": "POZ-MDM-KONTROL-01"}, follow_redirects=False)
    queue = client.get("/onay")
    assert "Arayüz Sanayi" in queue.text
    csrf = _csrf(queue.text)
    idem = re.search(r'name="idem" value="([^"]+)"', queue.text).group(1)
    task = re.search(r'action="/onay/([^"]+)"', queue.text).group(1)
    decided = client.post(
        f"/onay/{task}",
        data={"csrf": csrf, "idem": idem, "decision": "ONAY", "reason": "arayuz onayi tamam"},
        follow_redirects=False,
    )
    assert decided.status_code == 303
    detail = client.get(decided.headers["location"])
    assert "AKTIF" in detail.text
    assert "Arayüz Sanayi" in detail.text

    client.post("/cikis", data={"csrf": csrf}, follow_redirects=False)
    client.post("/giris", data={"position_code": "POZ-KURAL-YAZAR-01"}, follow_redirects=False)
    rule_form = client.get("/kurallar/yeni")
    csrf = _csrf(rule_form.text)
    made = client.post(
        "/kurallar/yeni",
        data={
            "csrf": csrf,
            "rule_id": "R8-ARAYUZ-001",
            "title": "Arayüz tekillik kuralı",
            "decision_key": "PARTY_GIRIS",
            "field": "mukerrer_resmi_kimlik",
            "when_fail": "== true",
            "when_pass": "== false",
            "outcome_fail": "KESIN_ENGEL",
            "fail_policy": "CLOSED",
            "source_ref": "BRM18-002",
            "valid_from": "2026-11-08",
            "idem": _idem(rule_form.text),
        },
        follow_redirects=False,
    )
    assert made.status_code == 303, made.headers
    rule = client.get("/kurallar/R8-ARAYUZ-001")
    csrf = _csrf(rule.text)
    client.post("/kurallar/R8-ARAYUZ-001/test", data={"csrf": csrf, "idem": _idem(rule.text)}, follow_redirects=False)
    rule = client.get("/kurallar/R8-ARAYUZ-001")
    csrf = _csrf(rule.text)
    client.post("/kurallar/R8-ARAYUZ-001/simule", data={"csrf": csrf, "idem": _idem(rule.text, 1)}, follow_redirects=False)
    rule = client.get("/kurallar/R8-ARAYUZ-001")
    csrf = _csrf(rule.text)
    client.post("/kurallar/R8-ARAYUZ-001/gonder", data={"csrf": csrf, "idem": _idem(rule.text, 2)}, follow_redirects=False)

    client.post("/cikis", data={"csrf": csrf}, follow_redirects=False)
    client.post("/giris", data={"position_code": "POZ-KURAL-ONAY-01"}, follow_redirects=False)
    queue = client.get("/onay")
    assert "Arayüz tekillik" in queue.text
    csrf = _csrf(queue.text)
    idem = re.search(r'name="idem" value="([^"]+)"', queue.text).group(1)
    task = re.search(r'action="/onay/([^"]+)"', queue.text).group(1)
    client.post(f"/onay/{task}", data={"csrf": csrf, "idem": idem, "decision": "ONAY", "reason": "arayuz kurali"}, follow_redirects=False)
    rule = client.get("/kurallar/R8-ARAYUZ-001")
    csrf = _csrf(rule.text)
    published = client.post("/kurallar/R8-ARAYUZ-001/yayinla", data={"csrf": csrf, "idem": _idem(rule.text, 3)}, follow_redirects=False)
    assert published.status_code == 303
    shown = client.get("/kurallar/R8-ARAYUZ-001")
    assert "YAYINDA_DEV_SENTETIK" in shown.text

    karar = client.get("/karar")
    csrf = _csrf(karar.text)
    result = client.post(
        "/karar",
        data={
            "csrf": csrf,
            "decision_key": "PARTY_GIRIS",
            "transaction_ref": "ARAYUZ-1",
            "field": "mukerrer_resmi_kimlik",
            "value": "true",
            "firma": "",
            "sektor": "",
            "idem": _idem(karar.text),
        },
    )
    assert "KESIN_ENGEL" in result.text
    assert "Gölge kip" in result.text
    client.post("/cikis", data={"csrf": csrf}, follow_redirects=False)
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"}, follow_redirects=False)
    alan = client.get("/alanlar")
    assert "SKU" in alan.text
    csrf = _csrf(alan.text)
    sku = client.post(
        "/alanlar/sku",
        data={"csrf": csrf, "idem": _idem(alan.text), "product_code": "UI01", "packaging_code": "PK1", "title": "Arayüz ürünü", "valid_from": "2026-01-01", "firma": "702", "sektor": "04"},
        follow_redirects=False,
    )
    assert sku.status_code == 303
    assert "UI01PK1" not in client.get("/alanlar").text
    page = client.get("/islevler")
    assert "Sağlama hanesini denetle" in page.text
    csrf = _csrf(page.text)
    bad = client.post("/islevler/gtin", data={"csrf": csrf, "idem": _idem(page.text), "gtin": "123"}, follow_redirects=False)
    assert bad.status_code == 303
    assert "hata=" in bad.headers["location"]
    gaps = client.get("/bosluklar")
    assert "40a gereksinim matrisi" in gaps.text
    chain = client.get("/denetim")
    assert "doğrulandı" in chain.text
