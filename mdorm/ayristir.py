"""Yerel madde bölütleme ve alan önerisi. Ağ yok. Hukuki görüş değildir."""

from __future__ import annotations

import multiprocessing
import os
import re
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.belge import _require_contract, can_read_document, load_verified
from mdorm.scope import can_see, hukuk_tenant_visible
from mdorm.clmprep import bind_library_clause
from mdorm.errors import MdormError
from mdorm.jsonutil import sha256_text
from mdorm.ocr_port import read_scan
from mdorm.present import mask
from mdorm.security import Principal
from mdorm.taxonomy import load_taxonomy
from mdorm.validators import mersis_bicim_uygun, tckn_gecerli, vkn_gecerli

RULE_VERSION = "kural-2026-11-12"
LOW = 0.60
MAX_PAGES = 40
MAX_TEXT = 400_000
PARSE_SECONDS = 5.0
_FOLD = str.maketrans(
    {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "â": "a",
        "î": "i",
        "û": "u",
        "Ç": "c",
        "Ğ": "g",
        "İ": "i",
        "Ö": "o",
        "Ş": "s",
        "Ü": "u",
        "Â": "a",
        "Î": "i",
        "Û": "u",
    }
)
_STOP = {"ve", "ile", "the", "and", "for", "bir", "olan"}
_HEAD = re.compile(
    r"(?im)^((?:madde\s+\d+[a-z]?|article\s+\d+[a-z]?|clause\s+\d+[a-z]?|\d+\s*[\.\)])\s*[-:]?\s*.*)$"
)


def fold(value: str) -> str:
    return value.translate(_FOLD).casefold()


def _tokens(value: str) -> set[str]:
    return {item for item in re.findall(r"[a-z0-9]{3,}", fold(value)) if item not in _STOP}


def match_library(text_value: str, clauses: list[dict]) -> tuple[str | None, float]:
    have = _tokens(text_value)
    best_code, best = None, 0.0
    for clause in clauses:
        title = _tokens(clause["title_tr"] + " " + clause["title_en"])
        if not title:
            continue
        score = round(len(have & title) / len(title), 3)
        if score > best:
            best_code, best = clause["code"], score
    if best < 0.4:
        return None, best
    return best_code, best


def segment_pages(pages: list[str]) -> list[dict]:
    found = []
    for number, page in enumerate(pages, start=1):
        lines = page.splitlines()
        heads = [index for index, line in enumerate(lines) if _HEAD.match(line.strip())]
        if not heads:
            body = page.strip()
            if body:
                found.append({"page_no": number, "label": f"sayfa {number}", "body": body})
            continue
        heads.append(len(lines))
        for start, end in zip(heads, heads[1:]):
            chunk = "\n".join(lines[start:end]).strip()
            if not chunk:
                continue
            label = lines[start].strip()[:160]
            found.append({"page_no": number, "label": label, "body": chunk})
    return found


def _mask_value(field: str, value: str) -> str:
    compact = re.sub(r"\s+", "", value)
    if field == "TARAF_TCKN" or tckn_gecerli(compact):
        return mask(compact) or "****"
    return value.strip()


def _fields(pages: list[str]) -> list[dict]:
    joined = [(number, page, fold(page)) for number, page in enumerate(pages, start=1)]
    specs = (
        ("TARAF_VKN", r"vkn\s*[: ]\s*(\d{10})", "TICARI", 0.86),
        ("TARAF_MERSIS", r"mersis\s*[: ]\s*(\d{16})", "TICARI", 0.72),
        ("TARAF_TCKN", r"tckn\s*[: ]\s*(\d{11})", "KISISEL", 0.84),
        ("IMZA_TARIHI", r"imza tarihi\s*[: ]\s*(\d{2}\.\d{2}\.\d{4})", "TICARI", 0.8),
        ("BASLANGIC", r"baslangic\s*[: ]\s*(\d{2}\.\d{2}\.\d{4})", "TICARI", 0.8),
        ("BITIS", r"bitis\s*[: ]\s*(\d{2}\.\d{2}\.\d{4})", "TICARI", 0.8),
        ("SURE", r"sure\s*[: ]\s*(\d+\s*ay)", "TICARI", 0.74),
        ("YENILEME", r"yenileme\s*[: ]\s*(\d+\s*yil)", "TICARI", 0.7),
        ("TUTAR", r"bedel\s*[: ]\s*(\d+(?:[.,]\d+)?)", "TICARI", 0.82),
        ("PARA_BIRIMI", r"bedel\s*[: ]\s*\d+(?:[.,]\d+)?\s*(try|tl|eur|usd)", "TICARI", 0.82),
        ("CEZA", r"cezai sart\s*[: ]\s*([^\n]{1,80})", "TICARI", 0.7),
        ("SLA", r"\bsla\s*[: ]\s*([^\n]{1,80})", "TICARI", 0.7),
        ("FESIH_BILDIRIM", r"fesih bildirimi\s*[: ]\s*(\d+\s*gun)", "TICARI", 0.74),
        ("UYGULANACAK_HUKUK", r"uygulanacak hukuk\s*[: ]\s*([^\n]{1,80})", "TICARI", 0.55),
        ("YETKILI_MAHKEME", r"yetkili mahkeme\s*[: ]\s*([^\n]{1,80})", "TICARI", 0.55),
        ("TARAF_UNVAN", r"unvan\s*[: ]\s*([^\n]{1,80})", "TICARI", 0.7),
    )
    rows = []
    for code, pattern, data_class, confidence in specs:
        regex = re.compile(pattern, re.IGNORECASE)
        for number, _raw, flat in joined:
            found = regex.search(flat)
            if not found:
                continue
            value = found.group(1).strip()
            dogrulama = "BICIM_YOK"
            if code == "TARAF_VKN":
                dogrulama = "REVIEW" if vkn_gecerli(value) else "BICIM_BOZUK"
                confidence = 0.86 if dogrulama == "REVIEW" else 0.42
            elif code == "TARAF_MERSIS":
                dogrulama = "REVIEW" if mersis_bicim_uygun(value) else "BICIM_BOZUK"
                confidence = 0.7 if dogrulama == "REVIEW" else 0.4
            elif code == "TARAF_TCKN":
                dogrulama = "REVIEW" if tckn_gecerli(value) else "BICIM_BOZUK"
                confidence = 0.84 if dogrulama == "REVIEW" else 0.4
            rows.append(
                {
                    "field_code": code,
                    "value": value,
                    "masked": _mask_value(code, value),
                    "confidence": confidence,
                    "page_no": number,
                    "dogrulama": dogrulama,
                    "data_class": data_class,
                }
            )
            break
    return rows


def _parse_fail(mesaj: str) -> None:
    raise MdormError(
        "AYRISTIRMA",
        mesaj,
        422,
        {"durum": "REVIEW", "karar": False, "hukuki_gorus": False},
    )


def _extract_pages(data: bytes, max_pages: int, max_text: int) -> list[str]:
    from io import BytesIO

    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(data))
        count = len(reader.pages)
    except Exception:
        _parse_fail("PDF okunamadı.")
    if count < 1 or count > max_pages:
        _parse_fail("Sayfa sayısı sınırı aşıldı.")
    pages: list[str] = []
    total = 0
    for page in reader.pages:
        try:
            text_value = page.extract_text() or ""
        except Exception:
            _parse_fail("Sayfa metni okunamadı.")
        total += len(text_value)
        if total > max_text:
            _parse_fail("Metin uzunluğu sınırı aşıldı.")
        pages.append(text_value)
    return pages


def _parse_context():
    if os.name == "nt":
        return multiprocessing.get_context("spawn")
    return multiprocessing.get_context("fork")


def _extract_worker(data: bytes, conn, max_pages: int, max_text: int) -> None:
    delay = float(os.environ.get("MDORM_PARSE_TEST_SLEEP") or 0)
    if delay > 0:
        time.sleep(delay)
    try:
        conn.send({"ok": True, "pages": _extract_pages(data, max_pages, max_text)})
    except MdormError as exc:
        conn.send({"ok": False, "mesaj": exc.mesaj})
    except Exception:
        conn.send({"ok": False, "mesaj": "PDF okunamadı."})
    finally:
        conn.close()


def _pages(data: bytes) -> list[str]:
    """Ayrıştırma sınırlı bir alt süreçte çalışır. Süre dolunca süreç sonlandırılır.

    Sınırlar argüman olarak gider. Windows spawn alt süreci üst sürecin
    monkeypatch'ini görmez; sabit /tmp yolu da kullanılmaz.
    """
    ctx = _parse_context()
    parent, child = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_extract_worker, args=(data, child, MAX_PAGES, MAX_TEXT))
    proc.start()
    child.close()
    proc.join(PARSE_SECONDS)
    if proc.is_alive():
        proc.terminate()
        proc.join(2)
        if proc.is_alive():
            proc.kill()
            proc.join(1)
        parent.close()
        _parse_fail("Ayrıştırma süresi aşıldı.")
    result = None
    if parent.poll(1):
        result = parent.recv()
    parent.close()
    proc.join(1)
    if not result or not result.get("ok"):
        _parse_fail((result or {}).get("mesaj") or "PDF okunamadı.")
    return list(result.get("pages") or [])


def suggest_type(session: Session, matched: set[str], contract_type: str | None) -> dict:
    types = session.execute(text("SELECT code FROM contract_type ORDER BY code")).scalars().all()
    best_code, best_score, best_missing = None, 0.0, []
    for code in types:
        required = [
            row
            for row in session.execute(
                text("SELECT clause_code FROM contract_type_clause WHERE type_code = :code ORDER BY clause_code"),
                {"code": code},
            ).scalars()
        ]
        if not required:
            continue
        missing = [item for item in required if item not in matched]
        score = round((len(required) - len(missing)) / len(required), 3)
        if score > best_score:
            best_code, best_score, best_missing = code, score, missing
    chosen = contract_type if contract_type in set(types) else best_code
    missing = best_missing
    if chosen and chosen != best_code:
        required = [
            row
            for row in session.execute(
                text("SELECT clause_code FROM contract_type_clause WHERE type_code = :code ORDER BY clause_code"),
                {"code": chosen},
            ).scalars()
        ]
        missing = [item for item in required if item not in matched]
    return {
        "oneri_tur": best_code,
        "secili_tur": chosen,
        "guven": best_score,
        "durum": "REVIEW",
        "karar": False,
        "eksik": missing,
        "hukuki_gorus": False,
    }


def analyse(session: Session, principal: Principal, document_id: str, now: datetime, root: Path) -> dict:
    if not principal.has("VERI_SORUMLUSU") and not principal.has("ANA_VERI_BIRIMI") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Ayrıştırmayı veri sorumlusu, ana veri veya hukuk başlatır.", 403)
    row, data = load_verified(session, principal, document_id, root, now)
    already = session.execute(
        text("SELECT count(*) FROM clause_extract WHERE document_id = :id"),
        {"id": document_id},
    ).scalar()
    if already:
        return _report(session, document_id, row["contract_id"])
    pages = _pages(data)
    text_layer = any(page.strip() for page in pages)
    ocr = {"durum": "YOK"}
    if not text_layer:
        ocr = read_scan(data)
    from ulid import ULID

    clauses = load_taxonomy()["clauses"]
    segments = segment_pages(pages) if text_layer else []
    matched: set[str] = set()
    for segment in segments:
        code, score = match_library(segment["label"] + "\n" + segment["body"], clauses)
        if code:
            matched.add(code)
        session.execute(
            text(
                """
                INSERT INTO clause_extract (id, document_id, page_no, label, body, library_code, confidence, rule_version)
                VALUES (:id, :doc, :page, :label, :body, :code, :score, :rule)
                """
            ),
            {
                "id": str(ULID()),
                "doc": document_id,
                "page": segment["page_no"],
                "label": segment["label"],
                "body": segment["body"][:4000],
                "code": code,
                "score": score,
                "rule": RULE_VERSION,
            },
        )
    for field in _fields(pages):
        session.execute(
            text(
                """
                INSERT INTO field_proposal (
                  id, document_id, contract_id, field_code, value_text, masked_value, value_sha,
                  confidence, page_no, clause_ref, dogrulama, data_class, created_at
                ) VALUES (
                  :id, :doc, :contract, :field, :value, :masked, :sha,
                  :score, :page, :ref, :dogrulama, :sinif, :at
                )
                """
            ),
            {
                "id": str(ULID()),
                "doc": document_id,
                "contract": row["contract_id"],
                "field": field["field_code"],
                "value": field["value"],
                "masked": field["masked"],
                "sha": sha256_text(field["value"]),
                "score": field["confidence"],
                "page": field["page_no"],
                "ref": None,
                "dogrulama": field["dogrulama"],
                "sinif": field["data_class"],
                "at": now,
            },
        )
    session.execute(
        text("UPDATE contract_document SET text_layer = :layer, page_count = :pages, ocr_status = :ocr WHERE id = :id"),
        {"layer": text_layer, "pages": len(pages), "ocr": ocr["durum"], "id": document_id},
    )
    contract = _require_contract(session, principal, row["contract_id"])
    report = suggest_type(session, matched, contract["type_code"])
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="BELGE_AYRISTIRILDI",
        object_ref=f"document:{document_id}",
        detail={"kural": RULE_VERSION, "madde": len(segments), "ocr": ocr["durum"], "karar": False},
    )
    report["ocr"] = ocr
    report["sayfa"] = len(pages)
    return report


def _report(session: Session, document_id: str, contract_id: str) -> dict:
    codes = {
        row.library_code
        for row in session.execute(
            text("SELECT library_code FROM clause_extract WHERE document_id = :id AND library_code IS NOT NULL"),
            {"id": document_id},
        )
        if row.library_code
    }
    contract = session.execute(text("SELECT type_code FROM contract_card WHERE id = :id"), {"id": contract_id}).one()
    report = suggest_type(session, codes, contract.type_code)
    report["yeniden"] = True
    return report


def list_extracts(session: Session, principal: Principal, document_id: str, root: Path, now: datetime) -> list[dict]:
    row, _data = load_verified(session, principal, document_id, root, now)
    if not can_read_document(principal, row):
        raise MdormError("KAPSAM", "Belge görünmez.", 403)
    rows = session.execute(
        text(
            """
            SELECT id, page_no, label, library_code, confidence, rule_version
            FROM clause_extract WHERE document_id = :id ORDER BY page_no, label
            """
        ),
        {"id": document_id},
    ).mappings()
    return [dict(item) for item in rows]


def list_proposals(session: Session, principal: Principal, contract_id: str) -> list[dict]:
    _require_contract(session, principal, contract_id)
    rows = session.execute(
        text(
            """
            SELECT p.id, p.field_code, p.masked_value, p.confidence, p.page_no, p.clause_ref,
                   p.dogrulama, p.data_class, d.decision, d.corrected_masked, d.actor_position, d.decided_at,
                   m.screen_label, m.clm_product, m.catalog_version
            FROM field_proposal p
            LEFT JOIN field_decision d ON d.proposal_id = p.id
            LEFT JOIN clm_field_map m ON m.field_code = p.field_code AND m.catalog_version = '2026-11-12'
            WHERE p.contract_id = :id
            ORDER BY p.field_code
            """
        ),
        {"id": contract_id},
    ).mappings()
    out = []
    for row in rows:
        item = dict(row)
        item["durum"] = item.pop("decision") or "ONERI"
        item["karar"] = False
        item["hukuk_kuyrugu"] = float(item["confidence"]) < LOW and item["durum"] == "ONERI"
        out.append(item)
    return out


def decide_proposal(session: Session, principal: Principal, proposal_id: str, body: dict, now: datetime) -> dict:
    row = session.execute(
        text(
            """
            SELECT p.id, p.contract_id, p.field_code, p.masked_value, p.confidence, p.data_class,
                   d.scope_firma, d.scope_sektor
            FROM field_proposal p
            JOIN contract_document d ON d.id = p.document_id
            WHERE p.id = :id
            """
        ),
        {"id": proposal_id},
    ).mappings().one_or_none()
    if row is None:
        raise MdormError("ONERI_YOK", "Alan önerisi yok.", 404)
    if not can_read_document(principal, row):
        raise MdormError("KAPSAM", "Öneri bu kapsamda görünmez.", 403)
    decision = str(body.get("karar") or "")
    if decision not in {"KABUL", "DUZELTME", "RED"}:
        raise MdormError("KARAR", "Karar KABUL, DUZELTME veya RED olabilir.", 422)
    low = float(row["confidence"]) < LOW
    if low and not principal.has("HUKUK"):
        raise MdormError("HUKUK_KUYRUGU", "Düşük güvenli alan hukuk incelemesi ister.", 403)
    if not principal.has("HUKUK") and not principal.has("VERI_SORUMLUSU") and not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Öneriyi veri sorumlusu, ana veri veya hukuk işler.", 403)
    taken = session.execute(text("SELECT 1 FROM field_decision WHERE proposal_id = :id"), {"id": proposal_id}).scalar()
    if taken:
        raise MdormError("ALINMIS", "Öneri zaten işlendi.", 409)
    corrected = str(body.get("deger") or "").strip()
    if decision == "DUZELTME" and not corrected:
        raise MdormError("DEGER", "Düzeltme yeni değer ister.", 422)
    masked = _mask_value(row["field_code"], corrected) if decision == "DUZELTME" else None
    from ulid import ULID

    session.execute(
        text(
            """
            INSERT INTO field_decision (
              id, proposal_id, decision, corrected_masked, corrected_sha, actor, actor_position, decided_at
            ) VALUES (:id, :proposal, :decision, :masked, :sha, :actor, :position, :at)
            """
        ),
        {
            "id": str(ULID()),
            "proposal": proposal_id,
            "decision": decision,
            "masked": masked,
            "sha": sha256_text(corrected) if decision == "DUZELTME" else None,
            "actor": principal.sub,
            "position": principal.position_code,
            "at": now,
        },
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="ALAN_" + decision,
        object_ref=f"proposal:{proposal_id}",
        detail={"alan": row["field_code"], "maske": masked or row["masked_value"], "karar": False},
    )
    return {"durum": decision, "karar": False, "alan": row["field_code"], "maske": masked or row["masked_value"]}


def accept_clause(session: Session, principal: Principal, extract_id: str, now: datetime) -> dict:
    row = session.execute(
        text(
            """
            SELECT e.id, e.library_code, e.body, e.page_no, d.contract_id, d.scope_firma, d.scope_sektor, d.data_class
            FROM clause_extract e
            JOIN contract_document d ON d.id = e.document_id
            WHERE e.id = :id
            """
        ),
        {"id": extract_id},
    ).mappings().one_or_none()
    if row is None or not row["library_code"]:
        raise MdormError("MADDE", "Eşleşmiş madde çıkarımı yok.", 404)
    if not can_read_document(principal, row):
        raise MdormError("KAPSAM", "Madde bu kapsamda görünmez.", 403)
    bound = bind_library_clause(session, principal, row["contract_id"], row["library_code"], row["body"][:500], now)
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="MADDE_KABUL",
        object_ref=f"contract:{row['contract_id']}",
        detail={"madde": row["library_code"], "sayfa": row["page_no"], "karar": False},
    )
    return {"durum": "KABUL", "karar": False, "library_code": row["library_code"], "clause_id": bound["id"]}


def field_map(session: Session) -> list[dict]:
    rows = session.execute(
        text(
            """
            SELECT field_code, catalog_version, clm_product, screen_label, mdorm_target, data_class, note
            FROM clm_field_map ORDER BY field_code
            """
        )
    ).mappings()
    return [dict(row) for row in rows]


def _queue_visible(principal: Principal, sektors, firmas) -> bool:
    if principal.can_read_business():
        return can_see(principal, sektors, firmas)
    return hukuk_tenant_visible(principal, sektors, firmas)


def legal_queue(session: Session, principal: Principal) -> list[dict]:
    if not principal.has("HUKUK"):
        raise MdormError("YETKI", "Hukuk kuyruğunu hukuk görür.", 403)
    rows = session.execute(
        text(
            """
            SELECT p.id, p.contract_id, p.field_code, p.masked_value, p.confidence, p.page_no, p.dogrulama,
                   doc.scope_firma, doc.scope_sektor
            FROM field_proposal p
            JOIN contract_document doc ON doc.id = p.document_id
            LEFT JOIN field_decision d ON d.proposal_id = p.id
            WHERE d.id IS NULL AND p.confidence < :low
            ORDER BY p.confidence, p.field_code
            """
        ),
        {"low": LOW},
    ).mappings()
    visible = [row for row in rows if _queue_visible(principal, row["scope_sektor"], row["scope_firma"])]
    return [
        {key: row[key] for key in ("id", "contract_id", "field_code", "masked_value", "confidence", "page_no", "dogrulama")}
        | {"durum": "ONERI", "karar": False}
        for row in visible
    ]
