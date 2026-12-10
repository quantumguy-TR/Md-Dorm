"""0.1.5 yaşam döngüsü. Yasal süre, tehlike sınıfı ve onay eşiği kodda yoktur.

Eksik katalog çağrıda reddedilir. Testin yazdığı satır örnektir, ek değildir.
MDM-F-006 MDM-F-007 MDM-F-009 MDM-F-014 MDM-F-016 MDM-F-022
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.engines import quality_score
from mdorm.anaveri import approve_master, create_master, require_approved
from mdorm.errors import MdormError
from mdorm.jsonutil import chain_hash
from mdorm.party import _new_id
from mdorm.present import mask
from mdorm.security import Principal

_ROOT = {"veri", "kural", "surec", "erisim"}
_ISSUE = {
    "ACIK": {"ATANDI"},
    "ATANDI": {"DUZELTILDI"},
    "DUZELTILDI": {"DOGRULANDI"},
    "DOGRULANDI": {"KAPALI"},
}
_SOURCES = {"MERSIS", "GIB", "KPS"}


def un_number_gecerli(value: str) -> bool:
    return bool(re.fullmatch(r"UN\d{4}", (value or "").upper()))


def _platform(principal: Principal) -> None:
    if not principal.has("VERI_PLATFORMU") and not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Bu yapılandırmayı platform veya ana veri birimi yazar.", 403)


def assign_product_category(session: Session, principal: Principal, product_id: str, category_id: str, valid_from, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Kategori atamasını veri sorumlusu yapar.", 403)
    require_approved(session, "product", product_id, frozenset({"ONAYLI"}))
    product = session.execute(text("SELECT scope_sektor FROM product WHERE id = :id"), {"id": product_id}).one_or_none()
    category = session.execute(text("SELECT level, sector_code FROM category WHERE id = :id"), {"id": category_id}).one_or_none()
    if product is None or category is None:
        raise MdormError("KAYIT_YOK", "Ürün veya kategori yok.", 404)
    if int(category.level) != 4:
        raise MdormError("KATEGORI", "Ürün yalnız seviye 4 kategoriye bağlanır.", 422)
    if category.sector_code and category.sector_code not in set(product.scope_sektor or []):
        raise MdormError("KAPSAM", "Kategori sektörü ürün kapsamının dışında.", 422)
    version = session.execute(
        text("SELECT COALESCE(MAX(version), 0) FROM product_category WHERE product_id = :id"),
        {"id": product_id},
    ).scalar()
    session.execute(
        text("UPDATE product_category SET valid_to = :valid_from WHERE product_id = :id AND valid_to IS NULL"),
        {"valid_from": valid_from, "id": product_id},
    )
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO product_category (id, product_id, category_id, version, valid_from, recorded_at)
            VALUES (:id, :product, :category, :version, :valid_from, :now)
            """
        ),
        {"id": row_id, "product": product_id, "category": category_id, "version": int(version) + 1, "valid_from": valid_from, "now": now},
    )
    return {"id": row_id, "version": int(version) + 1}


def add_customer_pack(session: Session, principal: Principal, party_id: str, sku_id: str, label: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Müşteri ambalajını veri sorumlusu yazar.", 403)
    if not label or len(label.strip()) < 2:
        raise MdormError("AMBALAJ", "Müşteri veya marka adı bu kayıttadır. Boş bırakılmaz.", 422)
    party = session.execute(text("SELECT status, scope_sektor, scope_firma FROM party WHERE id = :id"), {"id": party_id}).one_or_none()
    sku = session.execute(text("SELECT id, status FROM sku WHERE id = :id"), {"id": sku_id}).one_or_none()
    if party is None or party.status != "AKTIF" or sku is None or sku.status != "ONAYLI":
        raise MdormError("KAYIT_YOK", "Onaylı taraf ve onaylı SKU gerekir.", 422)
    from mdorm.scope import require_write_pair

    require_write_pair(principal, party.scope_sektor, party.scope_firma)
    created = create_master(
        session,
        table="customer_pack_spec",
        entity_type="customer_pack_spec",
        payload={"party_id": party_id, "sku_id": sku_id, "label": label.strip()},
        principal=principal,
        now=now,
        columns=("party_id", "sku_id", "label"),
    )
    return {"id": created["id"], "label": created["label"], "status": created["status"]}


def approve_customer_pack(session: Session, pack_id: str, principal: Principal, now: datetime) -> dict:
    from mdorm.scope import can_see

    party = session.execute(
        text(
            """
            SELECT p.scope_sektor, p.scope_firma
            FROM customer_pack_spec c
            JOIN party p ON p.id = c.party_id
            WHERE c.id = :id
            """
        ),
        {"id": pack_id},
    ).first()
    if party is None or not can_see(principal, party.scope_sektor, party.scope_firma):
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    approved = approve_master(
        session,
        table="customer_pack_spec",
        entity_type="customer_pack_spec",
        row_id=pack_id,
        principal=principal,
        now=now,
    )
    return {"id": approved["id"], "label": approved["label"], "status": approved["status"]}


def list_customer_packs(session: Session, principal: Principal | None = None) -> list[dict]:
    from mdorm.scope import scope_sql

    fragment, params = ("true", {})
    if principal is not None:
        fragment, params = scope_sql(principal, "p.scope_sektor", "p.scope_firma")
    rows = session.execute(
        text(
            f"""
            SELECT c.id, c.party_id, c.sku_id, c.label, c.status
            FROM customer_pack_spec c
            JOIN party p ON p.id = c.party_id
            WHERE c.status = 'ONAYLI' AND {fragment}
            ORDER BY c.label
            """
        ),
        params,
    ).mappings()
    return [dict(row) for row in rows]


def add_hazard(session: Session, principal: Principal, product_id: str, un_number: str, hazard_class: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Tehlikeli madde kaydını veri sorumlusu açar.", 403)
    if not un_number_gecerli(un_number):
        raise MdormError("UN_NO", "UN numarası UN ve dört rakam biçimindedir. Sınıf listesi ayrıca katalog ister.", 422)
    require_approved(session, "product", product_id, frozenset({"ONAYLI"}))
    catalog = session.execute(
        text("SELECT teyit FROM configurable_value WHERE list_code = 'HAZARD_CLASS' AND value_code = :code"),
        {"code": hazard_class},
    ).scalar()
    if catalog is None:
        raise MdormError("KATALOG_YOK", "HAZARD_CLASS kataloğunda bu sınıf yok. Sınıf uydurulmadı.", 409)
    if not catalog:
        raise MdormError("KATALOG_TEYITSIZ", "HAZARD_CLASS kataloğunda bu sınıf teyit bekliyor. Teyitsiz sınıf kullanılmadı.", 409)
    row_id = _new_id()
    session.execute(
        text("INSERT INTO product_hazard (id, product_id, un_number, hazard_class, recorded_at) VALUES (:id, :product, :un, :klass, :now)"),
        {"id": row_id, "product": product_id, "un": un_number.upper(), "klass": hazard_class, "now": now},
    )
    return {"id": row_id, "un_number": un_number.upper()}


def link_succession(session: Session, principal: Principal, predecessor_id: str, successor_id: str, valid_from, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Öncül ardıl bağını veri sorumlusu yazar.", 403)
    if predecessor_id == successor_id:
        raise MdormError("HIYERARSI", "Birim kendinin ardılı olamaz.", 422)
    for unit_id in (predecessor_id, successor_id):
        require_approved(session, "org_unit", unit_id, frozenset({"ONAYLI"}))
    seen = {successor_id}
    cursor = predecessor_id
    for _ in range(50):
        if cursor in seen:
            raise MdormError("HIYERARSI", "Öncül ardıl döngüsü kurulmaz.", 422)
        seen.add(cursor)
        cursor = session.execute(
            text("SELECT predecessor_id FROM org_succession WHERE successor_id = :id ORDER BY valid_from DESC LIMIT 1"),
            {"id": cursor},
        ).scalar()
        if cursor is None:
            break
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO org_succession (id, predecessor_id, successor_id, valid_from, recorded_at)
            VALUES (:id, :pred, :succ, :valid_from, :now)
            """
        ),
        {"id": row_id, "pred": predecessor_id, "succ": successor_id, "valid_from": valid_from, "now": now},
    )
    return {"id": row_id}


def succession_as_of(session: Session, unit_id: str, as_of) -> dict:
    row = session.execute(
        text(
            """
            SELECT successor_id, valid_from FROM org_succession
            WHERE predecessor_id = :id AND valid_from <= CAST(:as_of AS date) AND recorded_at <= :as_of
            ORDER BY valid_from DESC LIMIT 1
            """
        ),
        {"id": unit_id, "as_of": as_of},
    ).one_or_none()
    if row is None:
        return {"birim": unit_id, "ardil": None, "tarihsel": False}
    return {"birim": unit_id, "ardil": row.successor_id, "tarihsel": True, "gecerlilik": row.valid_from.isoformat()}


def save_field_card(session: Session, principal: Principal, body: dict) -> dict:
    _platform(principal)
    field = str(body.get("field_name") or "").strip()
    entity = str(body.get("entity_type") or "").strip()
    if not field or not entity:
        raise MdormError("ALAN_KARTI", "Varlık ve alan adı zorunlu.", 422)
    if body.get("example") is not True:
        raise MdormError("ALAN_KARTI", "Ekten gelmeyen kart example=true olmadan yazılmaz.", 422)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO field_card (id, entity_type, field_name, routine, critical, example, note)
            VALUES (:id, :entity, :field, :routine, :critical, true, :note)
            """
        ),
        {
            "id": row_id,
            "entity": entity,
            "field": field,
            "routine": bool(body.get("routine")),
            "critical": bool(body.get("critical")),
            "note": str(body.get("note") or "ÖRNEK. Alan kartı eki yok."),
        },
    )
    return {"id": row_id, "example": True}


def set_retention(session: Session, principal: Principal, data_class: str, period_days, note: str) -> dict:
    if not principal.has("KVKK_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Saklama önerisini KVKK veya hukuk yazar.", 403)
    if data_class not in {"ACIK", "IC", "GIZLI", "KISISEL"}:
        raise MdormError("VERI_SINIFI", "Veri sınıfı tanınmıyor.", 422)
    if not isinstance(period_days, int) or isinstance(period_days, bool) or period_days <= 0:
        raise MdormError("SAKLAMA", "Süre gün olarak açıkça verilmelidir. Varsayılan süre yok.", 422)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO retention_rule (id, data_class, period_days, proposed_days, note, proposed_by, approved_by, status)
            VALUES (:id, :klass, NULL, :days, :note, :actor, NULL, 'TASLAK')
            ON CONFLICT (data_class) DO UPDATE
              SET proposed_days = EXCLUDED.proposed_days, note = EXCLUDED.note, proposed_by = EXCLUDED.proposed_by,
                  approved_by = NULL, status = 'TASLAK', period_days = NULL
            """
        ),
        {"id": row_id, "klass": data_class, "days": period_days, "note": note or "Süre çağrıda verildi. Yasal süre uydurulmadı.", "actor": principal.sub},
    )
    return {"data_class": data_class, "period_days": None, "durum": "TASLAK"}


def approve_retention(session: Session, principal: Principal, data_class: str) -> dict:
    if not principal.has("KVKK_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Saklama onayını KVKK veya hukuk verir.", 403)
    row = session.execute(text("SELECT * FROM retention_rule WHERE data_class = :klass"), {"klass": data_class}).mappings().one_or_none()
    if row is None or row["proposed_days"] is None:
        raise MdormError("SAKLAMA", "Onaylanacak saklama önerisi yok.", 404)
    if principal.sub == row["proposed_by"]:
        raise MdormError("DORT_GOZ", "Saklama süresini öneren onaylayamaz.", 403)
    session.execute(
        text("UPDATE retention_rule SET period_days = proposed_days, status = 'ONAYLI', approved_by = :actor WHERE data_class = :klass"),
        {"actor": principal.sub, "klass": data_class},
    )
    return {"data_class": data_class, "period_days": int(row["proposed_days"]), "durum": "ONAYLI"}


_CANONICAL_TYPES = frozenset({"party", "bank_account", "contract_card"})


def canonical_type(value: str) -> str:
    key = (value or "").strip().lower()
    if key not in _CANONICAL_TYPES:
        raise MdormError("VARLIK", "Varlık türü party, bank_account veya contract_card olmalıdır.", 422)
    return key


def place_hold(session: Session, principal: Principal, entity_type: str, entity_id: str, reason: str, now: datetime) -> dict:
    if not principal.has("KVKK_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Hukuki bekletmeyi KVKK veya hukuk koyar.", 403)
    if not reason or len(reason) < 3:
        raise MdormError("GEREKCE", "Gerekçe zorunlu.", 422)
    kind = canonical_type(entity_type)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO legal_hold (id, entity_type, entity_id, reason, placed_by, placed_at)
            VALUES (:id, :entity, :subject, :reason, :actor, :now)
            """
        ),
        {"id": row_id, "entity": kind, "subject": entity_id, "reason": reason, "actor": principal.sub, "now": now},
    )
    return {"id": row_id, "durum": "BEKLEMEDE", "entity_type": kind}


def _next_chain(session: Session, table: str) -> tuple[int, str | None]:
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:name))"), {"name": table})
    last = session.execute(text(f"SELECT seq, row_hash FROM {table} ORDER BY seq DESC LIMIT 1")).one_or_none()
    if last is None:
        return 1, None
    return int(last.seq) + 1, str(last.row_hash).strip()


def destroy_party(session: Session, principal: Principal, party_id: str, now: datetime) -> dict:
    """A-09 açıkken imha tutanağı yazılmaz ve hiçbir kopya değiştirilmez."""
    if not principal.has("KVKK_SORUMLUSU"):
        raise MdormError("YETKI", "İmha talebini KVKK sorumlusu açar.", 403)
    party = session.execute(text("SELECT * FROM party WHERE id = :id"), {"id": party_id}).mappings().one_or_none()
    if party is None:
        raise MdormError("KAYIT_YOK", "Kayıt yok.", 404)
    hold = session.execute(
        text(
            """
            SELECT 1 FROM legal_hold
            WHERE entity_id = :id AND released_at IS NULL
              AND lower(entity_type) = 'party'
            """
        ),
        {"id": party_id},
    ).scalar()
    if hold:
        raise MdormError("HUKUKI_BEKLETME", "Hukuki bekletme varken imha yapılmaz.", 409)
    rule = session.execute(
        text("SELECT period_days, status, proposed_by, approved_by FROM retention_rule WHERE data_class = :klass"),
        {"klass": party["data_class"]},
    ).mappings().one_or_none()
    if rule is None or rule["status"] != "ONAYLI" or rule["period_days"] is None:
        raise MdormError("SAKLAMA_SURESI_YOK", "Onaylı saklama süresi yok. Süre uydurulmadı.", 409)
    if principal.sub in {rule["proposed_by"], rule["approved_by"]}:
        raise MdormError("DORT_GOZ", "Saklama süresini öneren veya onaylayan imha talebini açamaz.", 403)
    due = party["recorded_at"] + timedelta(days=int(rule["period_days"]))
    if now < due:
        raise MdormError("SURE_DOLMADI", "Yapılandırılan süre dolmadan imha talebi açılmaz.", 409)
    raise MdormError(
        "A09_ACIK",
        "A-09 açık. Salt eklemeli geçmiş, sürüm ve karar izi silinmediği için imha tutanağı yazılmaz ve kayıt değiştirilmez.",
        409,
    )


def record_access(session: Session, principal: Principal, object_ref: str, masked: bool, snapshot: dict, now: datetime) -> None:
    identifiers = []
    raws = []
    for item in snapshot.get("identifiers") or []:
        raw = str(item.get("id_value") or "")
        raws.append(raw)
        identifiers.append({"id_type": item.get("id_type"), "id_value": mask(raw)})
    detail = {"kimlikler": identifiers, "maskelendi": masked}
    blob = str(detail)
    for raw in raws:
        if raw and len(raw) > 4 and raw in blob:
            raise MdormError("ERISIM", "Erişim izine açık kimlik yazılmadı.", 500)
    seq, prev = _next_chain(session, "access_audit")
    row_id = _new_id()
    payload = {
        "actor": principal.sub,
        "created_at": now,
        "detail": detail,
        "id": row_id,
        "masked": masked,
        "object_ref": object_ref,
        "position_code": principal.position_code,
        "seq": seq,
    }
    digest = chain_hash(prev, payload)
    session.execute(
        text(
            """
            INSERT INTO access_audit (
              seq, id, actor, position_code, object_ref, masked, detail, prev_hash, row_hash, created_at
            ) VALUES (
              :seq, :id, :actor, :position, :object_ref, :masked, :detail, :prev, :digest, :now
            )
            """
        ),
        {
            "seq": seq,
            "id": row_id,
            "actor": principal.sub,
            "position": principal.position_code,
            "object_ref": object_ref,
            "masked": masked,
            "detail": Jsonb(detail),
            "prev": prev,
            "digest": digest,
            "now": now,
        },
    )


def persist_quality(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not principal.can_read_business():
        raise MdormError("YETKI", "Kalite kaydını bu rol yazamaz.", 403)
    scored = quality_score(body.get("dimensions") or {}, body.get("weights"), body.get("thresholds"))
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO quality_score_record (
              id, entity_type, entity_id, score, band, weights, thresholds, source_note, created_at
            ) VALUES (
              :id, :entity, :subject, :score, :band, :weights, :thresholds, :note, :now
            )
            """
        ),
        {
            "id": row_id,
            "entity": body.get("entity_type") or "party",
            "subject": body.get("entity_id") or "",
            "score": scored["skor"],
            "band": scored["bant"],
            "weights": Jsonb(body["weights"]),
            "thresholds": Jsonb(body["thresholds"]),
            "note": "ISTEKTE_VERILDI_VARSAYILAN_DEGIL"
            + ("" if scored["tam_olcum"] else f";KISMI_OLCUM_{scored['olculen_boyut']}/{scored['toplam_boyut']}"),
            "now": now,
        },
    )
    issue = None
    if body.get("open_issue"):
        cause = body.get("root_cause")
        if cause not in _ROOT:
            raise MdormError("KOK_NEDEN", "Kök neden veri, kural, surec veya erisim olmalıdır.", 422)
        issue = _new_id()
        session.execute(
            text(
                """
                INSERT INTO quality_issue (
                  id, entity_type, entity_id, status, root_cause, summary, opened_by, sla_due, created_at, updated_at
                ) VALUES (
                  :id, :entity, :subject, 'ACIK', :cause, :summary, :actor, NULL, :now, :now
                )
                """
            ),
            {
                "id": issue,
                "entity": body.get("entity_type") or "party",
                "subject": body.get("entity_id") or "",
                "cause": cause,
                "summary": body.get("summary") or scored["bant"],
                "actor": principal.sub,
                "now": now,
            },
        )
    return {"id": row_id, **scored, "sorun": issue, "sla": "SLA_YAPILANDIRILMADI"}


def move_issue(session: Session, principal: Principal, issue_id: str, status: str, now: datetime) -> dict:
    row = session.execute(text("SELECT * FROM quality_issue WHERE id = :id"), {"id": issue_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SORUN_YOK", "Sorun kaydı yok.", 404)
    if status not in _ISSUE.get(row["status"], set()):
        raise MdormError("DURUM", "Sorun geçişi açık, atandı, düzeltildi, doğrulandı, kapalı sırasındadır.", 409)
    if status == "DOGRULANDI" and principal.sub in {row["opened_by"], row["assignee"]}:
        raise MdormError("DORT_GOZ", "Sorunu açan veya düzelten doğrulayamaz.", 403)
    assignee = row["assignee"]
    verifier = row["verifier"]
    if status == "ATANDI":
        assignee = principal.sub
    if status == "DOGRULANDI":
        verifier = principal.sub
    session.execute(
        text("UPDATE quality_issue SET status = :status, assignee = :assignee, verifier = :verifier, updated_at = :now WHERE id = :id"),
        {"status": status, "assignee": assignee, "verifier": verifier, "now": now, "id": issue_id},
    )
    return {"id": issue_id, "durum": status, "sla": None if row["sla_due"] else "SLA_YAPILANDIRILMADI"}


def save_external_fixture(session: Session, principal: Principal, body: dict) -> dict:
    _platform(principal)
    source = str(body.get("source") or "").upper()
    if source not in _SOURCES:
        raise MdormError("KAYNAK", "Kaynak MERSIS, GIB veya KPS olmalıdır.", 422)
    if body.get("example") is not True:
        raise MdormError("ORNEK", "Canlı sicil yazılmaz. example=true zorunludur.", 422)
    row_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO external_fixture (id, source, id_type, id_value, payload, example)
            VALUES (:id, :source, :id_type, :id_value, :payload, true)
            """
        ),
        {
            "id": row_id,
            "source": source,
            "id_type": body.get("id_type"),
            "id_value": str(body.get("id_value") or ""),
            "payload": Jsonb(body.get("payload") or {"ornek": True}),
        },
    )
    return {"id": row_id, "example": True, "canli": False}


def verify_external(session: Session, settings, source: str, id_type: str, id_value: str) -> dict:
    if settings.external_live_calls:
        raise MdormError("CANLI_KAPALI", "Canlı MERSİS, GİB ve KPS kapalıdır.", 403)
    source = (source or "").upper()
    if source not in _SOURCES:
        raise MdormError("KAYNAK", "Kaynak MERSIS, GIB veya KPS olmalıdır.", 422)
    row = session.execute(
        text("SELECT payload, example FROM external_fixture WHERE source = :source AND id_type = :id_type AND id_value = :id_value"),
        {"source": source, "id_type": id_type, "id_value": id_value},
    ).one_or_none()
    if row is None:
        return {"sonuc": "DOGRULANAMADI", "ornek": False, "canli": False, "kaynak": source}
    return {"sonuc": "ORNEK_ESLESTI", "ornek": bool(row.example), "canli": False, "kaynak": source, "payload": row.payload}


def save_chain_table(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not principal.has("KURAL_SAHIBI") and not principal.has("VERI_PLATFORMU"):
        raise MdormError("YETKI", "Onay zinciri tablosunu kural sahibi veya platform yazar.", 403)
    if body.get("example") is not True:
        raise MdormError("ORNEK", "Yayınlanmış eşik eki yok. Tablo example=true olmadan yazılmaz.", 422)
    table_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO approval_chain_table (id, code, status, example, created_by, created_at)
            VALUES (:id, :code, 'TASLAK', true, :actor, :now)
            """
        ),
        {"id": table_id, "code": body["code"], "actor": principal.sub, "now": now},
    )
    for index, row in enumerate(body.get("rows") or [], start=1):
        titles = row.get("titles") or []
        if not titles:
            raise MdormError("ZINCIR", "Çıktı unvan listesi boş olamaz.", 422)
        if row.get("amount_gt") is None and not row.get("parameter_code"):
            raise MdormError("ESIK", "Satır ya açık tutar eşiği ya da parametre kodu taşır. Eşik uydurulmaz.", 422)
        session.execute(
            text(
                """
                INSERT INTO approval_chain_row (id, table_id, sort_no, sektor, amount_gt, parameter_code, titles)
                VALUES (:id, :table, :sort, :sektor, :amount, :parameter, :titles)
                """
            ),
            {
                "id": _new_id(),
                "table": table_id,
                "sort": index,
                "sektor": row.get("sektor"),
                "amount": row.get("amount_gt"),
                "parameter": row.get("parameter_code"),
                "titles": titles,
            },
        )
    return {"id": table_id, "example": True}


def publish_chain_table(session: Session, principal: Principal, table_id: str) -> dict:
    if not principal.has("BAGIMSIZ_GOZDEN_GECIREN"):
        raise MdormError("YETKI", "Zincir tablosunu bağımsız gözden geçiren yayınlar.", 403)
    row = session.execute(text("SELECT created_by, status FROM approval_chain_table WHERE id = :id"), {"id": table_id}).one_or_none()
    if row is None:
        raise MdormError("TABLO_YOK", "Onay zinciri tablosu yok.", 404)
    if principal.sub == row.created_by:
        raise MdormError("DORT_GOZ", "Tabloyu yazan yayınlayamaz.", 403)
    session.execute(text("UPDATE approval_chain_table SET status = 'YAYINDA_DEV_SENTETIK' WHERE id = :id"), {"id": table_id})
    return {"id": table_id, "durum": "YAYINDA_DEV_SENTETIK"}


def evaluate_chain(session: Session, code: str, sektor: str, tutar) -> dict:
    table = session.execute(
        text("SELECT id, example FROM approval_chain_table WHERE code = :code AND status = 'YAYINDA_DEV_SENTETIK'"),
        {"code": code},
    ).one_or_none()
    if table is None:
        raise MdormError("KURAL_YOK", "Yayındaki onay zinciri yok. Varsayılan zincir uygulanmadı.", 409)
    rows = session.execute(
        text("SELECT * FROM approval_chain_row WHERE table_id = :id ORDER BY sort_no"),
        {"id": table.id},
    ).mappings()
    titles: list[str] = []
    for row in rows:
        if row["sektor"] and row["sektor"] != sektor:
            continue
        if row["parameter_code"]:
            value = session.execute(
                text("SELECT value FROM parameter_definition WHERE code = :code"),
                {"code": row["parameter_code"]},
            ).scalar()
            if value is None:
                raise MdormError(
                    "PARAMETRE_YAPILANDIRILMADI",
                    f"{row['parameter_code']} değeri yok. Eşik uydurulmadı.",
                    409,
                    {"kod": row["parameter_code"]},
                )
            threshold = float(value)
        else:
            threshold = float(row["amount_gt"])
        if float(tutar) > threshold:
            titles.extend(row["titles"])
    return {"zincir": titles, "ornek": bool(table.example), "eslesme": bool(titles)}


def identity_status(settings) -> dict:
    missing = []
    if not settings.oidc_issuer:
        missing.append("issuer")
    if not settings.oidc_audience:
        missing.append("audience")
    if not settings.oidc_jwks_uri:
        missing.append("jwks")
    if not settings.oidc_client_id:
        missing.append("client_id")
    if settings.oidc_client_secret is None:
        missing.append("client_secret")
    return {
        "uygulama": "Standart OIDC JWKS doğrulaması kodda vardır. Sağlayıcı uydurulmadı.",
        "yapilandirma": "EKSIK" if missing else "VAR",
        "eksik_alanlar": missing,
        "sentetik_dev": bool(settings.allow_synthetic_oidc),
        "karar": "A-03",
        "not": "Eksik olan üretim sağlayıcı kararı ve yapılandırmasıdır. Doğrulama yolu, issuer gelmeden canlı sağlayıcıya bağlanmaz.",
    }
