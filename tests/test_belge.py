"""Sözleşme PDF alımı, ayrıştırma ve görüntüleme. Sentetik veri."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.ayristir import MAX_PAGES, _pages, match_library
from mdorm.belge import MAX_BYTES, UPLOAD_FRAME, read_bounded, sniff_pdf
from mdorm.errors import MdormError
from mdorm import ayristir
from mdorm.ocr_port import NETWORK_ATTEMPTS, read_scan
from mdorm.ayristir import legal_queue
from mdorm.taxonomy import load_taxonomy
from mdorm.party import utcnow
from mdorm.security import Principal, fixture_by_position
from mdorm.taxonomy import import_taxonomy
from mdorm.validators import sentetik_tckn, sentetik_vkn
from tests.pdfsynth import build_pdf
from ulid import ULID


def headers(client, position: str) -> dict:
    token = client.app.state.tokens.issue(fixture_by_position(position), "csrf")
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(ULID())}


def _party(session: Session, party_id: str, firma: str) -> None:
    raw = fixture_by_position("POZ-MDM-UZMAN-01")
    session.execute(
        text(
            """
            INSERT INTO party (
              id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note, status, version,
              data_class, scope_firma, scope_sektor, scope_note, source, valid_from, recorded_at,
              requested_by, requested_by_position, approved_by, approved_by_position
            ) VALUES (
              :id, :code, 'TUZEL', 'Sentetik Alici', 'Sentetik Alici', 'TR', false, 'sentetik', 'AKTIF', 1,
              'IC', ARRAY[:firma], ARRAY['04'], '', 'KULLANICI', '2026-01-01', :now,
              :sub, :pos, 'u-dev-kontrol', 'POZ-MDM-KONTROL-01'
            )
            """
        ),
        {"id": party_id, "code": party_id, "firma": firma, "now": utcnow(), "sub": raw["sub"], "pos": raw["position_code"]},
    )


def _contract(session: Session, contract_id: str, company: str) -> None:
    from tests.db_sahip import kart_yaz

    kart_yaz(
        session,
        """
        INSERT INTO contract_card (
          id, code, party_a, party_b, company_party_id, type_code, status, gate1, gate2, valid_from, version
        ) VALUES (
          :id, :code, :company, :company, :company, 'CT-01', 'KAPI1_BEKLIYOR', 'BEKLIYOR', 'BEKLIYOR', '2026-01-01', 1
        )
        """,
        {"id": contract_id, "code": contract_id, "company": company},
    )


def _sample(vkn: str, tckn: str, mersis: str) -> bytes:
    turkish = "\n".join(
        [
            "Madde 1 - Taraflar ve tanimlar",
            "Unvan: Sentetik Alici Limited",
            f"VKN {vkn}",
            f"MERSIS {mersis}",
            f"TCKN {tckn}",
            "Madde 4 - Sure, yururluk ve baslangic kosullari",
            "Imza tarihi 01.01.2026",
            "Baslangic 01.02.2026",
            "Bitis 01.02.2027",
            "Sure 12 ay",
            "Yenileme 1 yil",
        ]
    )
    english = "\n".join(
        [
            "Article 5 - Bedel, para birimi ve vergiler",
            "Price, Currency and Taxes",
            "Bedel 15000 TRY",
            "Madde 13 - Gecikme ve ifaya ekli cezai sart",
            "Cezai sart: gunluk 100 TRY",
            "Fesih bildirimi 30 gun",
            "Uygulanacak hukuk: Turk hukuku",
            "Yetkili mahkeme: Istanbul mahkemeleri",
            "Article 9 - Business Continuity, Cybersecurity & SLA",
            "SLA: uptime 99 percent",
        ]
    )
    return build_pdf([turkish, english])


def test_sihirli_bayt_ve_boyut():
    with pytest.raises(MdormError):
        sniff_pdf(b"not-a-pdf")
    with pytest.raises(MdormError):
        sniff_pdf(b"%PDF-" + b"0" * MAX_BYTES)


class _Parca:
    def __init__(self, parts: list[bytes]):
        self.parts = list(parts)
        self.calls = 0

    async def read(self, _size: int = -1) -> bytes:
        self.calls += 1
        if not self.parts:
            raise AssertionError("sınırdan sonra okundu")
        return self.parts.pop(0)


def test_yukleme_siniri_akista():
    class Dokunma:
        async def read(self, _size: int = -1) -> bytes:
            raise AssertionError("gövde okundu")

    with pytest.raises(MdormError) as early:
        asyncio.run(read_bounded(Dokunma(), str(MAX_BYTES + UPLOAD_FRAME + 1)))
    assert early.value.status == 413
    upload = _Parca([b"%PDF-" + b"a" * 100, b"b" * MAX_BYTES, b"ASLA"])
    with pytest.raises(MdormError) as streamed:
        asyncio.run(read_bounded(upload, None))
    assert streamed.value.status == 413
    assert upload.calls == 2
    assert upload.parts == [b"ASLA"]


def test_turkce_kaynak_cl01_cl04():
    pdf = build_pdf(
        [
            "Madde 1 - Taraflar ve tanımlar\nAlıcı unvanı Sentetik Limited",
            "Madde 4 - Süre, yürürlük ve başlangıç koşulları\nİmza tarihi 01.01.2026",
        ]
    )
    pages = _pages(pdf)
    assert "tanımlar" in pages[0] and "Alıcı" in pages[0]
    assert "yürürlük" in pages[1] and "İmza" in pages[1]
    clauses = load_taxonomy()["clauses"]
    code1, score1 = match_library(pages[0], clauses)
    code4, score4 = match_library(pages[1], clauses)
    assert code1 == "CL-01" and score1 >= 0.4
    assert code4 == "CL-04" and score4 >= 0.4


def test_bozuk_ve_sinirli_pdf(monkeypatch):
    with pytest.raises(MdormError) as broken:
        _pages(b"%PDF-1.4\n1 0 obj\n<< >>\ntrailer\n<< >>\n%%EOF\n")
    assert broken.value.kod == "AYRISTIRMA"
    assert broken.value.ayrintilar["durum"] == "REVIEW" and broken.value.ayrintilar["karar"] is False
    wide = build_pdf(["Madde 1"] * (MAX_PAGES + 1))
    with pytest.raises(MdormError) as pages:
        _pages(wide)
    assert pages.value.kod == "AYRISTIRMA" and "Sayfa" in pages.value.mesaj
    monkeypatch.setattr(ayristir, "MAX_TEXT", 30)
    with pytest.raises(MdormError) as long_text:
        _pages(build_pdf(["A" * 80]))
    assert long_text.value.kod == "AYRISTIRMA" and long_text.value.ayrintilar["karar"] is False

    monkeypatch.setenv("MDORM_PARSE_TEST_SLEEP", "30")
    monkeypatch.setattr(ayristir, "PARSE_SECONDS", 0.2)
    with pytest.raises(MdormError) as timed:
        _pages(b"%PDF-1.4\n")
    assert timed.value.ayrintilar["durum"] == "REVIEW"
    assert timed.value.ayrintilar["karar"] is False
    import multiprocessing

    assert [child for child in multiprocessing.active_children() if child.is_alive()] == []


def test_hukuk_kuyrugu_kapsam_suzer(clean):
    now = utcnow()
    with Session(clean) as session:
        _party(session, "sirket-a", "702")
        _party(session, "sirket-b", "701")
        _contract(session, "sz-a", "sirket-a")
        _contract(session, "sz-b", "sirket-b")
        for contract, firma, sektor, digest in (
            ("sz-a", "702", "04", "a" * 64),
            ("sz-b", "701", "01", "b" * 64),
        ):
            session.execute(
                text(
                    """
                    INSERT INTO contract_blob (sha256, mime, size_bytes, storage_key, created_at)
                    VALUES (:sha, 'application/pdf', 8, :key, :at)
                    """
                ),
                {"sha": digest, "key": digest[:2] + "/" + digest, "at": now},
            )
            session.execute(
                text(
                    """
                    INSERT INTO contract_document (
                      id, contract_id, contract_version, sha256, data_class, text_layer, page_count,
                      ocr_status, scope_firma, scope_sektor, uploaded_by, uploaded_at
                    ) VALUES (
                      :id, :contract, 1, :sha, 'TICARI', true, 1, 'YOK', ARRAY[:firma], ARRAY[:sektor], 'u', :at
                    )
                    """
                ),
                {"id": "doc-" + contract, "contract": contract, "sha": digest, "firma": firma, "sektor": sektor, "at": now},
            )
            session.execute(
                text(
                    """
                    INSERT INTO field_proposal (
                      id, document_id, contract_id, field_code, value_text, masked_value, value_sha,
                      confidence, page_no, clause_ref, dogrulama, data_class, created_at
                    ) VALUES (
                      :id, :doc, :contract, 'CEZA', 'sentetik', 'sentetik', :sha,
                      0.40, 1, NULL, 'BICIM_YOK', 'TICARI', :at
                    )
                    """
                ),
                {"id": "oneri-" + contract, "doc": "doc-" + contract, "contract": contract, "sha": digest, "at": now},
            )
        session.commit()
        limited = Principal("u-hukuk-702", "POZ-HUKUK-702", "Hukuk 702", ("HUKUK",), ("04",), ("702",))
        other = Principal("u-hukuk-701", "POZ-HUKUK-701", "Hukuk 701", ("HUKUK",), ("01",), ("701",))
        empty = fixture_by_position("POZ-HUKUK-01")
        bare = Principal(empty["sub"], empty["position_code"], empty["position_title"], tuple(empty["roles"]), tuple(empty["sektor"]), tuple(empty["firma"]))
        seen = {row["contract_id"] for row in legal_queue(session, limited)}
        assert seen == {"sz-a"}
        assert {row["contract_id"] for row in legal_queue(session, other)} == {"sz-b"}
        assert legal_queue(session, bare) == []


def test_ocr_kapali():
    assert NETWORK_ATTEMPTS == 0
    assert read_scan(b"%PDF-")["durum"] == "NOT_CONFIGURED"
    assert read_scan(b"%PDF-")["ag"] is False


def test_belge_ayristirma_kabul_ve_pdf(client, clean, tmp_path):
    client.app.state.settings.blob_root = str(tmp_path)
    vkn = sentetik_vkn()
    tckn = sentetik_tckn()
    mersis = "1234567890123456"
    pdf = _sample(vkn, tckn, mersis)
    with Session(clean) as session:
        _party(session, "sirket-a", "702")
        _party(session, "sirket-b", "701")
        _contract(session, "sz-pdf", "sirket-a")
        _contract(session, "sz-b", "sirket-b")
        import_taxonomy(session)
        session.commit()
    own = headers(client, "POZ-MDM-UZMAN-01")
    other = headers(client, "POZ-MDM-UZMAN-02")
    hukuk = headers(client, "POZ-HUKUK-702")
    bare = headers(client, "POZ-HUKUK-01")
    denied = client.post(
        "/v1/sozlesmeler/sz-pdf/belgeler",
        files={"dosya": ("a.pdf", pdf, "application/pdf")},
        data={"veri_sinifi": "TICARI"},
        headers=other,
    )
    assert denied.status_code == 403
    bad = client.post(
        "/v1/sozlesmeler/sz-pdf/belgeler",
        files={"dosya": ("a.pdf", b"hello", "application/pdf")},
        data={"veri_sinifi": "TICARI"},
        headers=own,
    )
    assert bad.status_code == 415
    first = client.post(
        "/v1/sozlesmeler/sz-pdf/belgeler",
        files={"dosya": ("sozlesme.pdf", pdf, "application/pdf")},
        data={"veri_sinifi": "TICARI"},
        headers=own,
    )
    assert first.status_code == 200
    body = first.json()
    assert body["yazildi"] is True and body["karar"] is False
    path = tmp_path / body["sha256"][:2] / body["sha256"]
    stamp = path.stat().st_mtime_ns
    second = client.post(
        "/v1/sozlesmeler/sz-pdf/belgeler",
        files={"dosya": ("tekrar.pdf", pdf, "application/pdf")},
        data={"veri_sinifi": "TICARI"},
        headers=own,
    )
    assert second.status_code == 200
    assert second.json()["yazildi"] is False
    assert path.stat().st_mtime_ns == stamp
    empty = client.post(
        "/v1/sozlesmeler/sz-pdf/belgeler",
        files={"dosya": ("bos.pdf", build_pdf([""]), "application/pdf")},
        data={"veri_sinifi": "TICARI"},
        headers=own,
    )
    assert empty.status_code == 200
    scanned = client.post(f"/v1/sozlesmeler/belgeler/{empty.json()['id']}/ayristir", headers=own)
    assert scanned.status_code == 200
    assert scanned.json()["ocr"]["durum"] == "NOT_CONFIGURED"
    report = client.post(f"/v1/sozlesmeler/belgeler/{body['id']}/ayristir", headers=own)
    assert report.status_code == 200
    parsed = report.json()
    assert parsed["karar"] is False and parsed["durum"] == "REVIEW" and parsed["eksik"]
    clauses = client.get(f"/v1/sozlesmeler/belgeler/{body['id']}/maddeler", headers=own)
    assert clauses.status_code == 200
    codes = {item["library_code"] for item in clauses.json()["maddeler"]}
    assert "CL-01" in codes and "CL-05" in codes
    page = next(item["page_no"] for item in clauses.json()["maddeler"] if item["library_code"] == "CL-05")
    assert page == 2
    proposals = client.get("/v1/sozlesmeler/sz-pdf/oneriler", headers=own)
    assert proposals.status_code == 200
    raw = proposals.text
    assert tckn not in raw and vkn in raw
    by_code = {item["field_code"]: item for item in proposals.json()["oneriler"]}
    assert by_code["TARAF_VKN"]["dogrulama"] == "REVIEW"
    assert by_code["TARAF_TCKN"]["masked_value"] != tckn
    assert by_code["TUTAR"]["durum"] == "ONERI" and by_code["TUTAR"]["karar"] is False
    assert by_code["UYGULANACAK_HUKUK"]["hukuk_kuyrugu"] is True
    blocked = client.post(f"/v1/sozlesmeler/oneriler/{by_code['UYGULANACAK_HUKUK']['id']}", json={"karar": "KABUL"}, headers=own)
    assert blocked.status_code == 403
    accepted = client.post(f"/v1/sozlesmeler/oneriler/{by_code['TUTAR']['id']}", json={"karar": "KABUL"}, headers=own)
    assert accepted.status_code == 200 and accepted.json()["durum"] == "KABUL" and accepted.json()["karar"] is False
    denied_bare = client.post(f"/v1/sozlesmeler/oneriler/{by_code['UYGULANACAK_HUKUK']['id']}", json={"karar": "KABUL"}, headers=bare)
    assert denied_bare.status_code == 403
    bare_queue = client.get("/v1/sozlesmeler/hukuk-kuyrugu", headers=bare)
    assert bare_queue.status_code == 200 and bare_queue.json()["kayitlar"] == []
    legal = client.post(f"/v1/sozlesmeler/oneriler/{by_code['UYGULANACAK_HUKUK']['id']}", json={"karar": "KABUL"}, headers=hukuk)
    assert legal.status_code == 200
    queue = client.get("/v1/sozlesmeler/hukuk-kuyrugu", headers=hukuk)
    assert queue.status_code == 200
    assert all(item["id"] != by_code["UYGULANACAK_HUKUK"]["id"] for item in queue.json()["kayitlar"])
    closed = client.get("/v1/sozlesmeler/hukuk-kuyrugu", headers=own)
    assert closed.status_code == 403
    mapping = client.get("/v1/sozlesmeler/alan-esleme", headers=own)
    assert mapping.status_code == 200
    assert mapping.json()["urun"] == "SECILMEDI"
    assert len(mapping.json()["alanlar"]) == 16
    full = client.get(f"/v1/sozlesmeler/belgeler/{body['id']}/pdf", headers=own)
    assert full.status_code == 200
    assert full.headers["content-disposition"].startswith("inline;")
    assert full.content.startswith(b"%PDF-")
    partial = client.get(f"/v1/sozlesmeler/belgeler/{body['id']}/pdf", headers={**own, "Range": "bytes=0-3"})
    assert partial.status_code == 206 and partial.content == b"%PDF"
    assert partial.headers["content-range"].startswith("bytes 0-3/")
    foreign = client.get(f"/v1/sozlesmeler/belgeler/{body['id']}/pdf", headers=other)
    assert foreign.status_code == 403
    client.post("/giris", data={"position_code": "POZ-HUKUK-01"})
    hidden = client.get("/sozlesmeler")
    assert hidden.status_code == 200 and "sz-pdf" not in hidden.text and "sz-b" not in hidden.text
    client.post("/giris", data={"position_code": "POZ-MDM-UZMAN-01"})
    listing = client.get("/sozlesmeler")
    assert listing.status_code == 200
    assert "sz-pdf" in listing.text
    assert "sz-b" not in listing.text
    page_html = client.get("/sozlesmeler/sz-pdf")
    assert page_html.status_code == 200
    assert 'id="pdf"' in page_html.text and "Alan önerileri" in page_html.text
    path.write_bytes(path.read_bytes() + b" ")
    tampered = client.get(f"/v1/sozlesmeler/belgeler/{body['id']}/pdf", headers=own)
    assert tampered.status_code == 409
    with Session(clean) as session:
        actions = session.execute(text("SELECT action FROM audit_log WHERE action LIKE 'BELGE_%' OR action LIKE 'ALAN_%'")).scalars().all()
        detail = session.execute(text("SELECT detail::text FROM audit_log")).scalars().all()
    assert "BELGE_ALINDI" in actions and "BELGE_OKUNDU" in actions and "ALAN_KABUL" in actions
    assert tckn not in " ".join(detail)


def test_yukle_olay_dongusu_disinda():
    import inspect

    from mdorm.ui.belge_routes import yukle

    assert not inspect.iscoroutinefunction(yukle)
    assert "await" not in inspect.getsource(yukle)


def test_correlation_olay_dongusu_disinda():
    import inspect

    from mdorm.main import create_app

    source = inspect.getsource(create_app)
    assert "run_in_threadpool(_early_auth, request)" in source
    assert "run_in_threadpool(_clm_blocked, request)" in source
