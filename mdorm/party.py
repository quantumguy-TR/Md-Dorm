"""Altın kayıt önerisi ve dört göz onayı.

MDM-F-017 MDM-F-020 MDM-F-021 MDM-F-002 MDM-F-003 MDM-F-004 MDM-F-019 MDM-F-023 MDM-N-007
BRM18-002 BRM18-003 BRM18-004 BRM18-006 BRM18-007 BRM18-009
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.constants import FORBIDDEN_BANK_CHANNELS
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title
from mdorm.validators import iban_gecerli, kimlik_dogrula

_CHANNEL = re.compile(r"^[A-Z_]{3,40}$")
_GRUP_ICI_NOTE = "Grup VKN listesi belgede yok. grup_ici hesaplanmadı."


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def require_parameter(session: Session, code: str) -> None:
    row = session.execute(text("SELECT value FROM parameter_definition WHERE code = :code"), {"code": code}).one_or_none()
    if row is None or row.value is None:
        raise MdormError(
            "PARAMETRE_YAPILANDIRILMADI",
            f"{code} yapılandırılmadı. Finans Parametre Kataloğu V1.1 ekte yok; varsayılan atanmadı.",
            409,
            {"parametre": code},
        )


def require_topic(topic: str) -> None:
    raise MdormError(
        "PARAMETRE_KATALOGU_YOK",
        f"{topic} için parametre kodu ve değeri uydurulmadı. İlgili ek bu pakette yok.",
        409,
        {"konu": topic},
    )


def _new_id() -> str:
    from ulid import ULID

    return str(ULID())


def _scope_note(session: Session, firmas: list[str], sektors: list[str]) -> str:
    notes: list[str] = []
    for code in sektors:
        row = session.execute(
            text("SELECT confirmation FROM ref_sector WHERE code = :code"),
            {"code": code},
        ).one_or_none()
        if row is None:
            raise MdormError("SEKTOR_YOK", f"Sektör kodu tasarım paketindeki listede yok: {code}", 422)
        if row.confirmation == "BOS":
            raise MdormError("SEKTOR_BOS", f"Sektör {code} boş koddur. Kapsama yazılmaz.", 422)
        if row.confirmation == "TEYIT_BEKLIYOR":
            notes.append(f"sektör {code} teyit bekliyor")
    for firma in firmas:
        row = session.execute(
            text("SELECT activity, confirmation FROM ref_logo_firm WHERE firma_no = :firma"),
            {"firma": firma},
        ).one_or_none()
        if row is None:
            raise MdormError("FIRMA_YOK", f"Firma numarası tasarım paketindeki listede yok: {firma}", 422)
        if row.activity != "AKTIF":
            notes.append(f"firma {firma} pasif veya yalnız geçmiş eşleme")
        notes.append("firma listesi A-11 ile teyit edilmedi")
    return "; ".join(dict.fromkeys(notes))


def _identifiers(payload: dict, country: str, party_type: str) -> list[dict]:
    items = payload.get("identifiers") or []
    if not items:
        raise MdormError("KIMLIK_ZORUNLU", "En az bir resmi kimlik zorunludur.", 422)
    seen = set()
    cleaned = []
    for item in items:
        id_type = item["id_type"]
        value = str(item["id_value"]).strip()
        from mdorm.validators import denetim_karakteri

        if denetim_karakteri(value):
            raise MdormError("BICIM", "Kimlik denetim karakteri içeremez.", 422)
        item_country = str(item.get("country") or country).upper()
        kimlik_dogrula(id_type, value, item_country)
        key = (id_type, item_country, value)
        if key in seen:
            raise MdormError("KIMLIK_TEKRAR", "Aynı kimlik gövdede tekrar ediyor.", 422)
        seen.add(key)
        cleaned.append({"id_type": id_type, "id_value": value, "country": item_country})
    types = {item["id_type"] for item in cleaned}
    if country == "TR" and party_type == "GERCEK" and "TCKN" not in types:
        raise MdormError("KIMLIK_ZORUNLU", "Türkiye'de gerçek kişi kaydı TCKN taşır.", 422)
    if country == "TR" and party_type == "TUZEL" and "VKN" not in types:
        raise MdormError("KIMLIK_ZORUNLU", "Türkiye'de tüzel kişi kaydı VKN taşır.", 422)
    if country != "TR" and "YABANCI_VERGI" not in types:
        raise MdormError("KIMLIK_ZORUNLU", "TR dışı kayıt yabancı vergi numarası taşır.", 422)
    return cleaned


def _party_payload(session: Session, payload: dict) -> dict:
    party_type = payload.get("party_type")
    if party_type not in {"TUZEL", "GERCEK"}:
        raise MdormError("GECERSIZ_PARTY", "party_type TUZEL veya GERCEK olmalıdır.", 422)
    title = str(payload.get("title_raw") or "").strip()
    from mdorm.validators import denetim_karakteri

    if denetim_karakteri(title):
        raise MdormError("BICIM", "Unvan denetim karakteri içeremez.", 422)
    if len(title) < 2:
        raise MdormError("UNVAN_ZORUNLU", "Unvan zorunludur.", 422)
    country = str(payload.get("country") or "").upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise MdormError("ULKE_GECERSIZ", "Ülke kodu iki harf olmalıdır.", 422)
    data_class = payload.get("data_class")
    if data_class not in {"ACIK", "IC", "GIZLI", "KISISEL"}:
        raise MdormError("VERI_SINIFI", "Veri sınıfı ACIK, IC, GIZLI veya KISISEL olmalıdır.", 422)
    firmas = [str(item) for item in payload.get("scope_firma") or []]
    sektors = [str(item) for item in payload.get("scope_sektor") or []]
    if not firmas or not sektors:
        raise MdormError("KAPSAM_ZORUNLU", "Firma ve sektör kapsamı zorunludur.", 422)
    roles = payload.get("roles") or []
    for role in roles:
        if role not in {"MUSTERI", "TEDARIKCI", "LOJISTIK", "BANKA", "KAMU"}:
            raise MdormError("ROL_GECERSIZ", "İş ortağı rolü tanınmıyor.", 422)
    links = []
    for link in payload.get("company_links") or []:
        firma = str(link["firma_no"])
        sektor = str(link["sektor"])
        status = link.get("status") or "AKTIF"
        if status not in {"AKTIF", "BLOKE", "PASIF"}:
            raise MdormError("BAG_DURUMU", "Şirket bağlantısı durumu geçersiz.", 422)
        links.append(
            {
                "firma_no": firma,
                "sektor": sektor,
                "logo_clcard_code": link.get("logo_clcard_code"),
                "logo_logicalref": link.get("logo_logicalref"),
                "status": status,
            }
        )
        firmas = list(dict.fromkeys([*firmas, firma]))
        sektors = list(dict.fromkeys([*sektors, sektor]))
    valid_from = _date(payload.get("valid_from"), "valid_from")
    valid_to = _date(payload.get("valid_to"), "valid_to") if payload.get("valid_to") else None
    if valid_to and valid_to <= valid_from:
        raise MdormError("TARIH", "Geçerlilik bitişi başlangıçtan sonra olmalıdır.", 422)
    note = _scope_note(session, firmas, sektors)
    return {
        "party_type": party_type,
        "title_raw": title,
        "title_norm": normalize_title(title),
        "country": country,
        "data_class": data_class,
        "scope_firma": firmas,
        "scope_sektor": sektors,
        "scope_note": note,
        "identifiers": _identifiers(payload, country, party_type),
        "roles": roles,
        "company_links": links,
        "valid_from": valid_from.isoformat(),
        "valid_to": valid_to.isoformat() if valid_to else None,
        "critical": bool(payload.get("critical")),
        "changed_fields": [str(item) for item in (payload.get("changed_fields") or [])],
        "grup_ici": False,
        "segment": _segment(payload),
        "segment_yaz": "segment" in payload and payload.get("segment") is not None,
        "kredi_esik": _kredi_esik(payload),
        "kredi_yaz": "kredi_esik" in payload and payload.get("kredi_esik") is not None,
    }


def _segment(payload: dict) -> str | None:
    if "segment" not in payload or payload.get("segment") is None:
        return None
    segment = str(payload.get("segment") or "").strip()
    if not segment or len(segment) > 40:
        raise MdormError("BICIM", "Segment boş olamaz.", 422)
    return segment


def _kredi_esik(payload: dict) -> str | None:
    if "kredi_esik" not in payload or payload.get("kredi_esik") is None:
        return None
    raw = payload.get("kredi_esik")
    if isinstance(raw, bool) or (isinstance(raw, float) and raw != raw):
        raise MdormError("BICIM", "Kredi eşiği sayı olmalıdır.", 422)
    if isinstance(raw, float):
        if raw in {float("inf"), float("-inf")}:
            raise MdormError("BICIM", "Kredi eşiği sayı olmalıdır.", 422)
        raw = format(Decimal(str(raw)), "f")
    else:
        raw = str(raw).strip()
    if raw.lower() in {"nan", "inf", "infinity", "+inf", "-inf", "+infinity", "-infinity"}:
        raise MdormError("BICIM", "Kredi eşiği sayı olmalıdır.", 422)
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise MdormError("BICIM", "Kredi eşiği sayı olmalıdır.", 422) from exc
    olcek = value.as_tuple().exponent
    if not value.is_finite() or value < 0 or value.adjusted() > 131071 or value.adjusted() < -131071 or (isinstance(olcek, int) and olcek < -16383):
        raise MdormError("BICIM", "Kredi eşiği sayı aralığının dışında.", 422)
    return format(value, "f")


def _date(value, field: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise MdormError("TARIH", f"{field} tarihi geçersiz.", 422) from exc


def _bank_payload(session: Session, payload: dict, channel: str) -> dict:
    if channel in FORBIDDEN_BANK_CHANNELS:
        raise MdormError(
            "BRM18_003",
            "Banka hesabı e-posta, telefon veya sözlü kanalla değiştirilemez.",
            422,
            {"kural": "BRM18-003"},
        )
    party_id = str(payload.get("party_id") or "")
    party = session.execute(text("SELECT id, status FROM party WHERE id = :id"), {"id": party_id}).one_or_none()
    if party is None or party.status != "AKTIF":
        raise MdormError("PARTY_YOK", "Banka hesabı yalnız onaylı altın kayda bağlanır.", 422)
    iban = str(payload.get("iban") or "")
    if not iban_gecerli(iban):
        raise MdormError("GECERSIZ_IBAN", "IBAN kontrolü geçmedi. TR için 26 karakter ve mod-97 gerekir.", 422)
    currency = str(payload.get("currency") or "").upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise MdormError("PARA_BIRIMI", "Para birimi üç harf olmalıdır. Kur listesi ekte yoktur.", 422)
    activate = bool(payload.get("activate"))
    verified_channel = payload.get("verified_channel")
    if activate:
        if not verified_channel or not _CHANNEL.fullmatch(str(verified_channel)):
            raise MdormError("TEYIT_KANALI", "Etkinleştirme için bağımsız teyit kanalı zorunludur.", 422)
        if verified_channel in FORBIDDEN_BANK_CHANNELS or verified_channel == channel:
            raise MdormError(
                "BRM18_004",
                "Teyit kanalı talep kanalı olamaz; e-posta, telefon ve sözlü kanal teyit sayılmaz.",
                422,
                {"kural": "BRM18-004"},
            )
    return {
        "party_id": party_id,
        "iban": re.sub(r"\s+", "", iban).upper(),
        "currency": currency,
        "activate": activate,
        "verified_channel": verified_channel,
    }


def _check_channel(channel: str) -> str:
    if not _CHANNEL.fullmatch(channel or ""):
        raise MdormError("KANAL", "Talep kanalı zorunludur ve büyük harf kod olmalıdır.", 422)
    return channel


def _duplicate(session: Session, identifiers: list[dict], ignore_party: str | None = None, ignore_request: str | None = None) -> None:
    for item in identifiers:
        row = session.execute(
            text(
                """
                SELECT party_id FROM party_identifier
                WHERE id_type = :id_type AND country = :country AND id_value = :id_value AND active
                """
            ),
            item,
        ).one_or_none()
        if row and row.party_id != ignore_party:
            raise MdormError(
                "BRM18_002",
                "Aynı resmi kimlikle ikinci altın kayıt açılamaz.",
                409,
                {"kural": "BRM18-002"},
            )
    pending = session.execute(
        text("SELECT id, payload, entity_id FROM change_request WHERE status = 'ONAY_BEKLIYOR' AND entity_type = 'party'")
    ).mappings()
    keys = {(item["id_type"], item["country"], item["id_value"]) for item in identifiers}
    for request in pending:
        if ignore_request and request["id"] == ignore_request:
            continue
        if ignore_party and request["entity_id"] == ignore_party:
            continue
        for item in request["payload"].get("identifiers") or []:
            key = (item.get("id_type"), item.get("country"), item.get("id_value"))
            if key in keys:
                raise MdormError("BRM18_002", "Aynı resmi kimlik onay bekleyen başka bir taleptedir.", 409, {"kural": "BRM18-002"})


def _source_for(principal: Principal, source: str) -> str:
    if source not in {"KULLANICI", "API", "DIS_KAYNAK", "GOC", "NEXUS_ONERI"}:
        raise MdormError("KAYNAK", "Kaynak türü geçersiz.", 422)
    if principal.has("SVC_NEXUS"):
        return "NEXUS_ONERI"
    if source == "NEXUS_ONERI":
        raise MdormError("KAYNAK", "NEXUS_ONERI kaynağını yalnız svc-nexus açabilir.", 403)
    return source


def _guard_change_type(change_type: int) -> None:
    if change_type not in {1, 2, 3}:
        raise MdormError("TIP", "Değişiklik tipi 1, 2 veya 3 olmalıdır.", 422)


def create_change_request(session: Session, principal: Principal, body: dict, now: datetime, correlation_id: str) -> dict:
    if not isinstance(body, dict):
        raise MdormError("BICIM", "Gövde JSON nesnesi olmalıdır.", 422)
    from mdorm.constants import CORRELATION_AZAMI, KKDM_AZAMI

    if len(correlation_id or "") > CORRELATION_AZAMI:
        raise MdormError("BICIM", "correlation_id en çok 200 karakter.", 422)
    kkdm_ham = body.get("kkdm_package_id")
    if kkdm_ham is not None and (not isinstance(kkdm_ham, str) or len(kkdm_ham) > KKDM_AZAMI):
        raise MdormError("BICIM", "kkdm_package_id en çok 200 karakter.", 422)
    for anahtar in ("change_type", "channel", "source", "entity_type", "payload"):
        if anahtar not in body:
            raise MdormError("BICIM", "Gövde eksik.", 422)
    if not principal.has("VERI_SORUMLUSU") and not principal.has("SVC_NEXUS"):
        raise MdormError("YETKI", "Değişiklik talebini veri sorumlusu veya Nexus servisi açar.", 403)
    _guard_change_type(int(body["change_type"]))
    channel = _check_channel(body["channel"])
    source = _source_for(principal, body["source"])
    entity_type = body["entity_type"]
    if entity_type == "party":
        payload = _party_payload(session, body["payload"])
        from mdorm.scope import require_write_pair

        require_write_pair(principal, payload.get("scope_sektor"), payload.get("scope_firma"))
        _duplicate(session, payload["identifiers"], body.get("entity_id"))
    elif entity_type == "bank_account":
        payload = _bank_payload(session, body["payload"], channel)
    else:
        raise MdormError("VARLIK", "Bu dilimde yalnız party ve bank_account talebi açılır.", 422)
    if entity_type == "party" and body.get("entity_id"):
        current = session.execute(text("SELECT id FROM party WHERE id = :id"), {"id": body["entity_id"]}).one_or_none()
        if current is None:
            raise MdormError("PARTY_YOK", "Güncellenecek altın kayıt yok.", 404)
    request_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO change_request (
              id, entity_type, entity_id, change_type, critical, payload, channel,
              requested_by, requested_by_position, last_modified_by, status,
              kkdm_package_id, source, created_at, updated_at
            ) VALUES (
              :id, :entity_type, :entity_id, :change_type, :critical, :payload, :channel,
              :requested_by, :position, :requested_by, 'TASLAK',
              :kkdm, :source, :now, :now
            )
            """
        ),
        {
            "id": request_id,
            "entity_type": entity_type,
            "entity_id": body.get("entity_id"),
            "change_type": int(body["change_type"]),
            "critical": bool(payload.get("critical")),
            "payload": Jsonb(payload),
            "channel": channel,
            "requested_by": principal.sub,
            "position": principal.position_code,
            "kkdm": body.get("kkdm_package_id"),
            "source": source,
            "now": now,
        },
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="TALEP_ACILDI",
        object_ref=f"change_request:{request_id}",
        detail={"entity_type": entity_type, "source": source, "correlation_id": correlation_id},
    )
    return {"id": request_id, "status": "TASLAK"}


def submit_change_request(session: Session, principal: Principal, request_id: str, now: datetime) -> dict:
    request = _own_draft(session, principal, request_id)
    payload = request["payload"]
    if request["entity_type"] == "party":
        _duplicate(session, payload["identifiers"], request["entity_id"])
    if request["critical"] and request["entity_id"]:
        session.execute(
            text(
                """
                UPDATE approval_task
                SET status = 'IPTAL', decision = 'IPTAL', reason = 'Kritik alan değişikliği bekleyen onayı düşürdü',
                    decided_at = :now
                WHERE subject_type = 'change_request' AND status = 'BEKLIYOR'
                  AND subject_id IN (
                    SELECT id FROM change_request WHERE entity_id = :entity AND status = 'ONAY_BEKLIYOR'
                  )
                """
            ),
            {"now": now, "entity": request["entity_id"]},
        )
        session.execute(
            text(
                """
                UPDATE change_request
                SET status = 'TASLAK', rejection_reason = 'Kritik değişiklik nedeniyle onay düştü', updated_at = :now
                WHERE entity_id = :entity AND status = 'ONAY_BEKLIYOR' AND id <> :id
                """
            ),
            {"now": now, "entity": request["entity_id"], "id": request_id},
        )
    if int(request["change_type"]) == 3:
        return _submit_tip3(session, principal, request, now)
    if int(request["change_type"]) == 1:
        return _submit_tip1(session, principal, request_id, now)
    task_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, stage, chain_role, requested_by)
            VALUES (:id, 'change_request', :subject, 'ANA_VERI_BIRIMI', 'BEKLIYOR', :now, 1, 'ANA_VERI_BIRIMI', :actor)
            """
        ),
        {"id": task_id, "subject": request_id, "now": now, "actor": principal.sub},
    )
    session.execute(
        text("UPDATE change_request SET status = 'ONAY_BEKLIYOR', updated_at = :now WHERE id = :id"),
        {"now": now, "id": request_id},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="TALEP_ONAYA_GONDERILDI",
        object_ref=f"change_request:{request_id}",
        detail={"gorev": task_id},
    )
    return {"id": request_id, "status": "ONAY_BEKLIYOR", "gorev": task_id}


_TIP1 = (("VERI_KONSEYI", 1), ("KOMITE", 2), ("ICRA_KURULU", 3))


def _submit_tip1(session, principal, request_id: str, now: datetime) -> dict:
    first = None
    for role, stage in _TIP1:
        task_id = _new_id()
        if stage == 1:
            first = task_id
        session.execute(
            text(
                """
                INSERT INTO approval_task (
                  id, subject_type, subject_id, required_role, status, created_at, stage, chain_role, requested_by
                ) VALUES (
                  :id, 'change_request', :subject, :role, :status, :now, :stage, :role, :actor
                )
                """
            ),
            {
                "id": task_id,
                "subject": request_id,
                "role": role,
                "status": "BEKLIYOR" if stage == 1 else "BEKLEMEDE",
                "now": now,
                "stage": stage,
                "actor": principal.sub,
            },
        )
    session.execute(
        text("UPDATE change_request SET status = 'ONAY_BEKLIYOR', updated_at = :now WHERE id = :id"),
        {"now": now, "id": request_id},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="TIP1_ZINCIR",
        object_ref=f"change_request:{request_id}",
        detail={"halkalar": [role for role, _stage in _TIP1]},
    )
    return {"id": request_id, "status": "ONAY_BEKLIYOR", "gorev": first, "tip": 1}


def _submit_tip3(session, principal, request, now: datetime) -> dict:
    if request["entity_type"] != "party":
        raise MdormError("TIP3_ALAN_KARTI_YOK", "Tip 3 bu dilimde yalnız party alan kartıyla yazılır.", 409)
    if request["critical"]:
        raise MdormError("TIP3_KRITIK", "Kritik alan Tip 3 ile yazılmaz.", 409)
    fields = request["payload"].get("changed_fields") or []
    if not fields:
        raise MdormError("TIP3_ALAN_KARTI_YOK", "Tip 3 değişen alan listesi ve alan kartı olmadan yazılmaz.", 409)
    for field in fields:
        card = session.execute(
            text("SELECT routine, critical FROM field_card WHERE entity_type = :entity AND field_name = :field"),
            {"entity": request["entity_type"], "field": field},
        ).one_or_none()
        if card is None:
            raise MdormError("TIP3_ALAN_KARTI_YOK", f"{field} için alan kartı yok. Kart uydurulmadı.", 409)
        if card.critical or not card.routine:
            raise MdormError("TIP3_UYGUN_DEGIL", f"{field} rutin alan kartında değil.", 409)
    result = _apply_party(session, principal, request, now, "tip3", "rutin alan kartı")
    session.execute(
        text("UPDATE change_request SET status = 'ONAYLANDI', updated_at = :now, entity_id = :entity WHERE id = :id"),
        {"now": now, "entity": result["entity_id"], "id": request["id"]},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="TIP3_OTOMATIK",
        object_ref=f"party:{result['entity_id']}",
        detail={"alanlar": fields, "not": "Örnek kart testte verilir. Ekten kart yüklenmedi."},
    )
    return {"id": request["id"], "status": "AKTIF", "tip": 3, "entity_id": result["entity_id"]}


def _own_draft(session: Session, principal: Principal, request_id: str):
    row = session.execute(text("SELECT * FROM change_request WHERE id = :id"), {"id": request_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("TALEP_YOK", "Değişiklik talebi yok.", 404)
    if row["requested_by"] != principal.sub:
        raise MdormError("YETKI", "Talebi yalnız açan pozisyon düzenler.", 403)
    if row["status"] != "TASLAK":
        raise MdormError("DURUM", "Yalnız taslak talep onaya gönderilir.", 409)
    return row


def decide_approval(session: Session, principal: Principal, task_id: str, decision: str, reason: str, now: datetime, correlation_id: str) -> dict:
    if decision not in {"ONAY", "IADE"}:
        raise MdormError("KARAR", "Karar ONAY veya IADE olmalıdır.", 422)
    if not reason or len(reason.strip()) < 3:
        raise MdormError("GEREKCE", "Gerekçe zorunludur.", 422)
    task = session.execute(
        text(
            """
            SELECT t.*, c.payload, r.scope AS rule_scope
            FROM approval_task t
            LEFT JOIN change_request c ON t.subject_type = 'change_request' AND c.id = t.subject_id
            LEFT JOIN rule_definition r ON t.subject_type LIKE 'rule%' AND r.rule_id = t.subject_id
            WHERE t.id = :id
            """
        ),
        {"id": task_id},
    ).mappings().one_or_none()
    if task is None or task["status"] != "BEKLIYOR":
        raise MdormError("GOREV_YOK", "Bekleyen onay görevi yok.", 404)
    from mdorm.scope import annotate_merge, task_visible

    task = annotate_merge(session, task)
    if not task_visible(principal, task):
        raise MdormError("GOREV_YOK", "Bekleyen onay görevi yok.", 404)
    payload = task.get("payload") or {}
    bos_kapsam = isinstance(payload, dict) and payload.get("bos_kapsam") is True
    if not principal.has(task["required_role"]) and not (bos_kapsam and principal.has("BT_YONETICISI")):
        raise MdormError("YETKI", "Bu onay görevi için rol yok.", 403)
    if task["subject_type"] == "merge":
        from mdorm.masterdata import apply_merge

        if decision != "ONAY":
            raise MdormError("KARAR", "Birleştirme iadesi bu dilimde ayrı uçtur.", 422)
        result = apply_merge(session, principal, task, now, correlation_id)
        session.execute(
            text(
                """
                UPDATE approval_task
                SET status = 'ONAYLANDI', decision = 'ONAY', reason = :reason, decided_by = :actor,
                    decided_by_position = :position, decided_at = :now
                WHERE id = :id
                """
            ),
            {"reason": reason.strip(), "actor": principal.sub, "position": principal.position_code, "now": now, "id": task["id"]},
        )
        return result
    if task["subject_type"] == "change_request":
        return _decide_change(session, principal, task, decision, reason.strip(), now, correlation_id)
    if task["subject_type"] in {"rule", "rule_rollback", "rule_retire"}:
        from mdorm.rulebook import decide_rule_task

        return decide_rule_task(session, principal, task, decision, reason.strip(), now, correlation_id)
    if task["subject_type"] == "rule_request":
        from mdorm.rulebook import decide_nexus_rule_request

        return decide_nexus_rule_request(session, principal, task, decision, reason.strip(), now, correlation_id)
    if task["subject_type"] == "oznitelik":
        from mdorm.katalog import oznitelik_karar

        return oznitelik_karar(session, principal, task, decision, reason.strip(), now)
    if task["subject_type"] == "nexus_birlestirme":
        from mdorm.nexus_oku import birlestirme_iade, birlestirme_uygula

        if decision == "IADE":
            return birlestirme_iade(session, principal, task, now)
        return birlestirme_uygula(session, principal, task, now)
    raise MdormError("GOREV", "Görev türü tanınmıyor.", 422)


def _decide_change(session, principal, task, decision, reason, now, correlation_id) -> dict:
    request = session.execute(text("SELECT * FROM change_request WHERE id = :id"), {"id": task["subject_id"]}).mappings().one()
    if principal.sub in {request["requested_by"], request["last_modified_by"]}:
        raise MdormError(
            "DORT_GOZ",
            "Kaydı açan veya son değiştiren aynı kaydı onaylayamaz.",
            403,
            {"kural": "BRM18-007"},
        )
    if decision == "ONAY" and int(request["change_type"]) == 1:
        current_stage = int(task["stage"] or 1)
        prior = session.execute(
            text(
                """
                SELECT decided_by FROM approval_task
                WHERE subject_type = 'change_request' AND subject_id = :subject AND status = 'ONAYLANDI'
                """
            ),
            {"subject": request["id"]},
        ).scalars()
        if principal.sub in set(prior):
            raise MdormError("DORT_GOZ", "Zincirin önceki halkasını onaylayan sonraki halkayı onaylayamaz.", 403)
        nxt = session.execute(
            text(
                """
                SELECT id, required_role FROM approval_task
                WHERE subject_type = 'change_request' AND subject_id = :subject AND status = 'BEKLEMEDE' AND stage > :stage
                ORDER BY stage LIMIT 1
                """
            ),
            {"subject": request["id"], "stage": current_stage},
        ).one_or_none()
        if nxt is not None:
            session.execute(
                text(
                    """
                    UPDATE approval_task
                    SET status = 'ONAYLANDI', decision = 'ONAY', reason = :reason, decided_by = :actor,
                        decided_by_position = :position, decided_at = :now
                    WHERE id = :id
                    """
                ),
                {"reason": reason, "actor": principal.sub, "position": principal.position_code, "now": now, "id": task["id"]},
            )
            session.execute(text("UPDATE approval_task SET status = 'BEKLIYOR' WHERE id = :id"), {"id": nxt.id})
            return {"durum": "ONAY_BEKLIYOR", "talep": request["id"], "gorev": nxt.id, "halka": nxt.required_role}
    if decision == "IADE" and int(request["change_type"]) == 1:
        session.execute(
            text(
                """
                UPDATE approval_task
                SET status = 'IPTAL', decision = 'IPTAL', reason = 'Zincir iade', decided_at = :now
                WHERE subject_id = :subject AND subject_type = 'change_request' AND status = 'BEKLEMEDE'
                """
            ),
            {"now": now, "subject": request["id"]},
        )
    if decision == "IADE":
        session.execute(
            text(
                """
                UPDATE approval_task
                SET status = 'IADE', decision = 'IADE', reason = :reason, decided_by = :actor,
                    decided_by_position = :position, decided_at = :now
                WHERE id = :id
                """
            ),
            {"reason": reason, "actor": principal.sub, "position": principal.position_code, "now": now, "id": task["id"]},
        )
        session.execute(
            text(
                """
                UPDATE change_request
                SET status = 'TASLAK', rejection_reason = :reason, updated_at = :now
                WHERE id = :id
                """
            ),
            {"reason": reason, "now": now, "id": request["id"]},
        )
        append_audit(
            session,
            at=now,
            actor=principal.sub,
            position=principal.position_code,
            action="TALEP_IADE",
            object_ref=f"change_request:{request['id']}",
            detail={"gorev": task["id"]},
        )
        return {"durum": "TASLAK", "talep": request["id"]}
    if request["entity_type"] == "bos_kapsam":
        from mdorm.boskapsam import uygula_bos_kapsam

        result = uygula_bos_kapsam(session, request)
    elif request["entity_type"] == "party":
        result = _apply_party(session, principal, request, now, correlation_id, reason)
    else:
        result = _apply_bank(session, principal, request, now, correlation_id, reason)
    session.execute(
        text(
            """
            UPDATE approval_task
            SET status = 'ONAYLANDI', decision = 'ONAY', reason = :reason, decided_by = :actor,
                decided_by_position = :position, decided_at = :now
            WHERE id = :id
            """
        ),
        {"reason": reason, "actor": principal.sub, "position": principal.position_code, "now": now, "id": task["id"]},
    )
    session.execute(
        text("UPDATE change_request SET status = 'ONAYLANDI', updated_at = :now, entity_id = :entity WHERE id = :id"),
        {"now": now, "entity": result["entity_id"], "id": request["id"]},
    )
    return result


def _apply_party(session, principal, request, now, correlation_id, reason) -> dict:
    payload = request["payload"]
    _duplicate(session, payload["identifiers"], request["entity_id"], request["id"])
    if request["entity_id"]:
        current = session.execute(text("SELECT * FROM party WHERE id = :id"), {"id": request["entity_id"]}).mappings().one()
        version = int(current["version"]) + 1
        party_id = current["id"]
        code = current["code"]
        from mdorm.ilerleme import _istek_kur

        _istek_kur(session, principal)
        params = _party_params(payload, principal, now, version, party_id, code, request)
        session.execute(
            text(
                """
                SELECT mdorm_parti_onay_yaz(
                  :id, :title_raw, :title_norm, :country, :data_class,
                  :scope_firma, :scope_sektor, :scope_note, :version, :valid_from, :valid_to, :now
                )
                """
            ),
            params,
        )
        _replace_children(session, party_id, payload)
        if payload.get("segment_yaz"):
            session.execute(
                text("UPDATE party SET segment = :segment WHERE id = :id"),
                {"id": party_id, "segment": payload.get("segment")},
            )
        if payload.get("kredi_yaz"):
            session.execute(
                text("UPDATE party SET kredi_esik = :kredi WHERE id = :id"),
                {"id": party_id, "kredi": Decimal(str(payload.get("kredi_esik")))},
            )
        event = "party.updated"
    else:
        party_id = _new_id()
        version = 1
        code = _next_code(session)
        session.execute(
            text(
                """
                INSERT INTO party (
                  id, code, party_type, title_raw, title_norm, country, grup_ici, grup_ici_note,
                  status, version, data_class, scope_firma, scope_sektor, scope_note, source,
                  valid_from, valid_to, recorded_at, requested_by, requested_by_position,
                  approved_by, approved_by_position, segment, kredi_esik
                ) VALUES (
                  :id, :code, :party_type, :title_raw, :title_norm, :country, :grup_ici, :grup_note,
                  'AKTIF', :version, :data_class, :scope_firma, :scope_sektor, :scope_note, :source,
                  :valid_from, :valid_to, :now, :requested_by, :requested_position,
                  :approver, :approver_position, :segment, :kredi_esik
                )
                """
            ),
            _party_params(payload, principal, now, version, party_id, code, request),
        )
        _replace_children(session, party_id, payload)
        event = "party.created"
    session.execute(text("SELECT mdorm_grup_ici_esle(:id)"), {"id": party_id})
    snapshot = _snapshot(session, party_id)
    session.execute(
        text(
            """
            INSERT INTO entity_version (
              entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
              approved_by, approved_by_position, source, valid_from, recorded_at
            ) VALUES (
              'party', :id, :version, :snapshot, :diff, :reason, :changed_by, :changed_position,
              :approved_by, :approved_position, :source, :valid_from, :now
            )
            """
        ),
        {
            "id": party_id,
            "version": version,
            "snapshot": Jsonb(snapshot),
            "diff": Jsonb({"onceki_surum": version - 1}) if version > 1 else None,
            "reason": reason,
            "changed_by": request["requested_by"],
            "changed_position": request["requested_by_position"],
            "approved_by": principal.sub,
            "approved_position": principal.position_code,
            "source": request["source"],
            "valid_from": payload["valid_from"],
            "now": now,
        },
    )
    _outbox(session, event, party_id, {"party_id": party_id, "version": version, "code": code}, correlation_id, now)
    if payload.get("critical"):
        _outbox(
            session,
            "party.critical_changed",
            party_id,
            {"party_id": party_id, "version": version},
            correlation_id,
            now,
        )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="PARTY_ONAYLANDI",
        object_ref=f"party:{party_id}",
        detail={"version": version, "talep": request["id"], "correlation_id": correlation_id},
    )
    return {"durum": "AKTIF", "entity_id": party_id, "code": code, "version": version}


def _party_params(payload, principal, now, version, party_id, code, request) -> dict:
    return {
        "id": party_id,
        "code": code,
        "party_type": payload["party_type"],
        "title_raw": payload["title_raw"],
        "title_norm": payload["title_norm"],
        "country": payload["country"],
        "grup_ici": None,
        "grup_note": _GRUP_ICI_NOTE,
        "version": version,
        "data_class": payload["data_class"],
        "scope_firma": payload["scope_firma"],
        "scope_sektor": payload["scope_sektor"],
        "scope_note": payload["scope_note"],
        "source": request["source"],
        "valid_from": payload["valid_from"],
        "valid_to": payload["valid_to"],
        "now": now,
        "requested_by": request["requested_by"],
        "requested_position": request["requested_by_position"],
        "approver": principal.sub,
        "approver_position": principal.position_code,
        "segment": payload.get("segment"),
        "kredi_esik": Decimal(str(payload["kredi_esik"])) if payload.get("kredi_esik") else None,
    }


def _replace_children(session, party_id: str, payload: dict) -> None:
    session.execute(text("UPDATE party_identifier SET active = false WHERE party_id = :id"), {"id": party_id})
    for item in payload["identifiers"]:
        session.execute(
            text(
                """
                INSERT INTO party_identifier (party_id, id_type, id_value, country, active)
                VALUES (:party_id, :id_type, :id_value, :country, true)
                ON CONFLICT (party_id, id_type, country)
                DO UPDATE SET id_value = EXCLUDED.id_value, active = true
                """
            ),
            {"party_id": party_id, **item},
        )
    for role in payload["roles"]:
        session.execute(
            text(
                """
                INSERT INTO party_role (party_id, role_type) VALUES (:party_id, :role)
                ON CONFLICT DO NOTHING
                """
            ),
            {"party_id": party_id, "role": role},
        )
    for link in payload["company_links"]:
        session.execute(
            text(
                """
                INSERT INTO party_company_link (party_id, firma_no, sektor, logo_clcard_code, logo_logicalref, status)
                VALUES (:party_id, :firma_no, :sektor, :logo_clcard_code, :logo_logicalref, :status)
                ON CONFLICT (party_id, firma_no, sektor)
                DO UPDATE SET logo_clcard_code = EXCLUDED.logo_clcard_code,
                              logo_logicalref = EXCLUDED.logo_logicalref,
                              status = EXCLUDED.status
                """
            ),
            {"party_id": party_id, **link},
        )


def _next_code(session) -> str:
    session.execute(text("SELECT pg_advisory_xact_lock(71003)"))
    current = session.execute(
        text("SELECT code FROM party WHERE code ~ '^BP-[0-9]+$' ORDER BY length(code) DESC, code DESC LIMIT 1")
    ).scalar()
    number = 1 if not current else int(str(current).rsplit("-", 1)[1]) + 1
    return f"BP-{number:07d}"


def _snapshot(session, party_id: str) -> dict:
    party = dict(session.execute(text("SELECT * FROM party WHERE id = :id"), {"id": party_id}).mappings().one())
    party["valid_from"] = party["valid_from"].isoformat()
    party["valid_to"] = party["valid_to"].isoformat() if party["valid_to"] else None
    party["recorded_at"] = party["recorded_at"].isoformat()
    party["scope_firma"] = list(party["scope_firma"])
    party["scope_sektor"] = list(party["scope_sektor"])
    if isinstance(party.get("kredi_esik"), Decimal):
        party["kredi_esik"] = format(party["kredi_esik"], "f")
    identifiers = [dict(row) for row in session.execute(text("SELECT id_type, id_value, country, active FROM party_identifier WHERE party_id = :id"), {"id": party_id}).mappings()]
    roles = [row[0] for row in session.execute(text("SELECT role_type FROM party_role WHERE party_id = :id ORDER BY 1"), {"id": party_id})]
    links = [dict(row) for row in session.execute(text("SELECT firma_no, sektor, logo_clcard_code, logo_logicalref, status FROM party_company_link WHERE party_id = :id"), {"id": party_id}).mappings()]
    return {"party": party, "identifiers": identifiers, "roles": roles, "company_links": links}


def _apply_bank(session, principal, request, now, correlation_id, reason) -> dict:
    payload = request["payload"]
    if principal.sub == request["requested_by"]:
        raise MdormError("DORT_GOZ", "Hesabı talep eden teyit eden olamaz.", 403, {"kural": "BRM18-007"})
    status = "AKTIF" if payload["activate"] else "TEYIT_BEKLIYOR"
    bank_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO bank_account (
              id, party_id, iban, currency, status, verified_channel, verified_by_subject,
              verified_by_position, verified_at, request_channel
            ) VALUES (
              :id, :party_id, :iban, :currency, :status, :channel, :actor, :position,
              CASE WHEN :status = 'AKTIF' THEN :now ELSE NULL END, :request_channel
            )
            """
        ),
        {
            "id": bank_id,
            "party_id": payload["party_id"],
            "iban": payload["iban"],
            "currency": payload["currency"],
            "status": status,
            "channel": payload.get("verified_channel") if status == "AKTIF" else None,
            "actor": principal.sub if status == "AKTIF" else None,
            "position": principal.position_code if status == "AKTIF" else None,
            "now": now,
            "request_channel": request["channel"],
        },
    )
    event = "bank_account.verified" if status == "AKTIF" else "bank_account.pending"
    _outbox(session, event, bank_id, {"bank_account_id": bank_id, "party_id": payload["party_id"], "status": status}, correlation_id, now)
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="BANKA_KARARI",
        object_ref=f"bank_account:{bank_id}",
        detail={"status": status, "talep": request["id"]},
    )
    return {"durum": status, "entity_id": bank_id, "party_id": payload["party_id"]}


def _outbox(session, event_type: str, subject: str, payload: dict, correlation_id: str | None, now: datetime) -> None:
    session.execute(
        text(
            """
            INSERT INTO outbox_event (id, type, subject, payload, correlation_id, schema_version, created_at)
            VALUES (:id, :type, :subject, :payload, :correlation_id, '1', :now)
            """
        ),
        {
            "id": _new_id(),
            "type": event_type,
            "subject": subject,
            "payload": Jsonb(payload),
            "correlation_id": correlation_id,
            "now": now,
        },
    )


def party_as_of(session: Session, party_id: str, as_of: datetime | None) -> dict | None:
    if as_of is None:
        row = session.execute(text("SELECT id FROM party WHERE id = :id"), {"id": party_id}).one_or_none()
        if row is None:
            return None
        return _snapshot(session, party_id)
    return session.execute(
        text(
            """
            SELECT snapshot FROM entity_version
            WHERE entity_type = 'party' AND entity_id = :id
              AND valid_from <= CAST(:as_of AS date)
              AND recorded_at <= :as_of
            ORDER BY version DESC LIMIT 1
            """
        ),
        {"id": party_id, "as_of": as_of},
    ).scalar()


def search_parties(session: Session, principal: Principal, q: str | None, vkn: str | None, firma: str | None, esik: float | None = None) -> list[dict]:
    clauses = ["1=1"]
    params: dict = {}
    from mdorm.scope import scope_sql

    fragment, scope_params = scope_sql(principal)
    clauses.append(fragment)
    params.update(scope_params)
    if q and esik is not None:
        if not 0 < float(esik) <= 1:
            raise MdormError("ESIK", "Benzerlik eşiği çağrıda 0 ile 1 arasında verilmelidir. Varsayılan eşik yoktur.", 422)
        params["q"] = normalize_title(q)
        params["esik"] = str(float(esik))
        session.execute(text("SELECT set_config('pg_trgm.similarity_threshold', :esik, true)"), {"esik": params["esik"]})
        clauses.append("title_norm % :q")
    elif q:
        params["q"] = normalize_title(q)
        clauses.append("(title_norm COLLATE mdorm_tr_ci = :q COLLATE mdorm_tr_ci OR title_norm ILIKE '%' || :q || '%')")
    if vkn:
        clauses.append(
            "EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = party.id AND i.id_type = 'VKN' AND i.id_value = :vkn AND i.active)"
        )
        params["vkn"] = vkn
    if firma:
        clauses.append("(:firma_sorgu = ANY(scope_firma) OR EXISTS (SELECT 1 FROM party_company_link l WHERE l.party_id = party.id AND l.firma_no = :firma_sorgu))")
        params["firma_sorgu"] = firma
    rows = session.execute(
        text(
            f"""
            SELECT id, code, title_raw, party_type, status, version, data_class, scope_sektor,
                   CASE WHEN CAST(:qmark AS text) IS NULL THEN NULL ELSE similarity(title_norm, CAST(:qmark AS text)) END AS benzerlik
            FROM party WHERE {' AND '.join(clauses)} ORDER BY code LIMIT 50
            """
        ),
        {**params, "qmark": params.get("q")},
    ).mappings()
    from mdorm.present import mask

    kayitlar = []
    for row in rows:
        item = dict(row)
        if item.get("party_type") == "GERCEK" and not principal.has("KVKK_SORUMLUSU") and item.get("title_raw"):
            item["title_raw"] = mask(str(item["title_raw"]))
        kayitlar.append(item)
    return kayitlar


def deactivate_party(session: Session, principal: Principal, party_id: str) -> dict:
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Pasifleştirme alan sahibi onayını ve parametreyi ister. Bu uç parametre kontrolünde durur.", 403)
    require_parameter(session, "PRM-MDM-02")
    raise MdormError("ACIK_ISLEM_KONTROLU_YOK", "PRM-MDM-02 olsa da açık işlem sinyali (BRM18-016) bağlı değil.", 409)


def payment_window(session: Session) -> dict:
    require_parameter(session, "PRM-PAY-04")
    return {"uygulandi": False}


def migrated_bank_window(session: Session) -> dict:
    require_parameter(session, "PRM-MDM-04")
    return {"uygulandi": False}
