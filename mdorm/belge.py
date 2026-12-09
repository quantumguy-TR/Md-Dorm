"""İçerik adresli sözleşme PDF deposu. Üzerine yazma yoktur."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.scope import can_see, hukuk_tenant_visible
from mdorm.security import Principal

MAX_BYTES = 8 * 1024 * 1024
UPLOAD_FRAME = 64 * 1024
READ_CHUNK = 64 * 1024
MIME = "application/pdf"


def content_length_exceeds(header: str | None) -> bool:
    if header is None or str(header).strip() == "":
        return False
    try:
        total = int(str(header).strip())
    except ValueError:
        raise MdormError("BELGE", "Content-Length geçersiz.", 400)
    if total < 0:
        raise MdormError("BELGE", "Content-Length geçersiz.", 400)
    return total > MAX_BYTES + UPLOAD_FRAME


def read_bounded_sync(upload, content_length: str | None) -> bytes:
    """Senkron okuma. Olay döngüsünde veritabanı beklenmez."""
    if content_length_exceeds(content_length):
        raise MdormError("BELGE", "Belge boyutu sınırı dışında.", 413)
    handle = getattr(upload, "file", None)
    if handle is None:
        raise MdormError("BELGE", "Dosya PDF değil. Sihirli bayt uyuşmuyor.", 415)
    parts: list[bytes] = []
    got = 0
    while True:
        chunk = handle.read(READ_CHUNK)
        if not chunk:
            break
        if got + len(chunk) > MAX_BYTES:
            raise MdormError("BELGE", "Belge boyutu sınırı dışında.", 413)
        parts.append(chunk)
        got += len(chunk)
    data = b"".join(parts)
    sniff_pdf(data)
    return data


async def read_bounded(upload, content_length: str | None) -> bytes:
    """İstek boyutu ve parça sınırı. Sınır aşılınca kalan gövde okunmaz."""
    if content_length_exceeds(content_length):
        raise MdormError("BELGE", "Belge boyutu sınırı dışında.", 413)
    parts: list[bytes] = []
    got = 0
    while True:
        chunk = await upload.read(READ_CHUNK)
        if not chunk:
            break
        if got + len(chunk) > MAX_BYTES:
            raise MdormError("BELGE", "Belge boyutu sınırı dışında.", 413)
        parts.append(chunk)
        got += len(chunk)
    data = b"".join(parts)
    sniff_pdf(data)
    return data


def sniff_pdf(data: bytes) -> None:
    if not data.startswith(b"%PDF-"):
        raise MdormError("BELGE", "Dosya PDF değil. Sihirli bayt uyuşmuyor.", 415)
    if len(data) > MAX_BYTES or len(data) < 8:
        raise MdormError("BELGE", "Belge boyutu sınırı dışında.", 413)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _path(root: Path, digest: str) -> Path:
    return root / digest[:2] / digest


def _write_new(path: Path, data: bytes, digest: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o640)
    except FileExistsError:
        current = hashlib.sha256(path.read_bytes()).hexdigest()
        if current != digest:
            raise MdormError("BELGE_HASH", "Depodaki dosya kayıtlı özete uymuyor.", 409)
        return False
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return True


def _contract(session: Session, contract_id: str):
    return session.execute(
        text(
            """
            SELECT c.id, c.code, c.version, c.type_code, c.status,
                   COALESCE(c.company_party_id, c.party_a) AS company_id,
                   p.scope_firma, p.scope_sektor
            FROM contract_card c
            LEFT JOIN party p ON p.id = COALESCE(c.company_party_id, c.party_a)
            WHERE c.id = :id
            """
        ),
        {"id": contract_id},
    ).mappings().one_or_none()


def contract_visible(principal: Principal, sektors, firmas) -> bool:
    if principal.has("HUKUK"):
        return hukuk_tenant_visible(principal, sektors, firmas)
    return can_see(principal, sektors, firmas)


def _visible(principal: Principal, row) -> bool:
    return contract_visible(principal, row["scope_sektor"], row["scope_firma"])


def _require_contract(session: Session, principal: Principal, contract_id: str):
    row = _contract(session, contract_id)
    if row is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    if not _visible(principal, row):
        raise MdormError("KAPSAM", "Sözleşme bu kapsamda görünmez.", 403)
    if not principal.has("HUKUK") and not principal.can_read_business():
        raise MdormError("YETKI", "Sözleşme belgesini iş verisi okuru görür.", 403)
    return row


def store_pdf(
    session: Session,
    principal: Principal,
    contract_id: str,
    data: bytes,
    data_class: str,
    now: datetime,
    root: Path,
) -> dict:
    if not principal.has("VERI_SORUMLUSU") and not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Belgeyi veri sorumlusu veya ana veri yükler.", 403)
    if data_class not in {"TICARI", "KISISEL"}:
        raise MdormError("SINIF", "Veri sınıfı TICARI veya KISISEL olabilir.", 422)
    sniff_pdf(data)
    contract = _require_contract(session, principal, contract_id)
    digest = _digest(data)
    existing = session.execute(
        text(
            """
            SELECT id, sha256, page_count, ocr_status, data_class
            FROM contract_document
            WHERE contract_id = :contract AND sha256 = :sha
            """
        ),
        {"contract": contract_id, "sha": digest},
    ).mappings().one_or_none()
    path = _path(root, digest)
    wrote = _write_new(path, data, digest)
    if existing:
        return {
            "id": existing["id"],
            "sha256": digest,
            "yeniden": False,
            "yazildi": False,
            "veri_sinifi": existing["data_class"],
        }
    session.execute(
        text(
            """
            INSERT INTO contract_blob (sha256, mime, size_bytes, storage_key, created_at)
            VALUES (:sha, :mime, :size, :key, :at)
            ON CONFLICT (sha256) DO NOTHING
            """
        ),
        {"sha": digest, "mime": MIME, "size": len(data), "key": f"{digest[:2]}/{digest}", "at": now},
    )
    from ulid import ULID

    document_id = str(ULID())
    session.execute(
        text(
            """
            INSERT INTO contract_document (
              id, contract_id, contract_version, sha256, data_class, text_layer, page_count,
              ocr_status, scope_firma, scope_sektor, uploaded_by, uploaded_at
            ) VALUES (
              :id, :contract, :version, :sha, :sinif, false, 0,
              'BEKLIYOR', :firma, :sektor, :actor, :at
            )
            """
        ),
        {
            "id": document_id,
            "contract": contract_id,
            "version": contract["version"],
            "sha": digest,
            "sinif": data_class,
            "firma": list(contract["scope_firma"] or []),
            "sektor": list(contract["scope_sektor"] or []),
            "actor": principal.sub,
            "at": now,
        },
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="BELGE_ALINDI",
        object_ref=f"contract:{contract_id}",
        detail={"belge": document_id, "sha256": digest, "bayt": len(data), "sinif": data_class, "yazildi": wrote},
    )
    return {"id": document_id, "sha256": digest, "yeniden": False, "yazildi": wrote, "veri_sinifi": data_class}


def _document(session: Session, document_id: str):
    return session.execute(
        text(
            """
            SELECT d.id, d.contract_id, d.contract_version, d.sha256, d.data_class, d.text_layer,
                   d.page_count, d.ocr_status, d.scope_firma, d.scope_sektor, b.storage_key, b.size_bytes
            FROM contract_document d
            JOIN contract_blob b ON b.sha256 = d.sha256
            WHERE d.id = :id
            """
        ),
        {"id": document_id},
    ).mappings().one_or_none()


def can_read_document(principal: Principal, row) -> bool:
    if row["data_class"] == "KISISEL" and not principal.can_view_sensitive() and not principal.has("HUKUK"):
        return False
    return _visible(principal, row)


def load_verified(session: Session, principal: Principal, document_id: str, root: Path, now: datetime) -> tuple[dict, bytes]:
    row = _document(session, document_id)
    if row is None:
        raise MdormError("BELGE_YOK", "Sözleşme belgesi yok.", 404)
    if not can_read_document(principal, row):
        append_audit(
            session,
            at=now,
            actor=principal.sub,
            position=principal.position_code,
            action="BELGE_ERISIM_RED",
            object_ref=f"document:{document_id}",
            detail={"sinif": row["data_class"]},
        )
        session.commit()
        raise MdormError("KAPSAM", "Belge bu kapsam veya veri sınıfında görünmez.", 403)
    path = root / row["storage_key"]
    if not path.is_file():
        raise MdormError("BELGE_YOK", "Depoda dosya yok.", 404)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise MdormError("BELGE_HASH", "Dosya kayıtlı özete uymuyor.", 409)
    return dict(row), data


def slice_range(data: bytes, header: str | None) -> tuple[int, bytes, str | None]:
    size = len(data)
    if not header:
        return 200, data, None
    if not header.startswith("bytes=") or "," in header:
        raise MdormError("ARALIK", "Tek bayt aralığı gerekir.", 416)
    spec = header.removeprefix("bytes=")
    if spec.startswith("-"):
        length = int(spec[1:] or "0")
        if length <= 0:
            raise MdormError("ARALIK", "Aralık boş.", 416)
        start = max(size - length, 0)
        end = size - 1
    else:
        start_s, _, end_s = spec.partition("-")
        start = int(start_s or "0")
        end = int(end_s) if end_s else size - 1
    if start < 0 or start >= size or end < start:
        raise MdormError("ARALIK", "Aralık belgenin dışında.", 416)
    end = min(end, size - 1)
    chunk = data[start : end + 1]
    return 206, chunk, f"bytes {start}-{end}/{size}"
