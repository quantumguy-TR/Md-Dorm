"""Sözleşme merkezi taslak. Altın kayıt party tablosudur.

0.1.27 contract_card kapıları korunur. Resmi taşıma ve CLM olayı uygulanmaz.
"""

from __future__ import annotations

from datetime import datetime, timezone

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.jsonutil import canonical, sha256_text
from mdorm.official_port import verify_company, verify_person
from mdorm.party import _new_id
from mdorm.security import Principal

CONTRACT_DRAFT = "sozlesme-entegrasyon-taslak-1"
_PII = frozenset({"tckn", "vkn", "mersis", "id_value", "identifiers", "email", "telefon"})
_EVENT_DRAFT = (
    {"clm": "contract.version.activated", "mdorm": None, "not": "signed ile eşdeğer sayılmadı"},
    {"clm": "contract.obligation.updated", "mdorm": None, "not": "changed ile eşdeğer sayılmadı"},
    {"clm": "partner.created", "mdorm": None, "not": "party.created ile eşdeğer sayılmadı"},
)


def _aware(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise MdormError("TARIH", f"{field} saat dilimi taşımalıdır. Eksik tarih kapıyı açmaz.", 422)
    return value.astimezone(timezone.utc)


def _sees_company(principal: Principal, firmas: list[str]) -> bool:
    if principal.has("ANA_VERI_BIRIMI") or principal.has("IC_DENETIM") or principal.has("HUKUK"):
        return True
    if not principal.firma:
        return False
    return bool(set(principal.firma) & set(firmas))


def _party(session: Session, party_id: str) -> dict:
    row = session.execute(
        text("SELECT id, party_type, status, scope_firma, scope_sektor FROM party WHERE id = :id"),
        {"id": party_id},
    ).mappings().one_or_none()
    if row is None or row["status"] != "AKTIF":
        raise MdormError("PARTY_YOK", "Taraf onaylı altın kayıt olmalıdır.", 422)
    return dict(row)


def add_representation(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Temsil kaydını veri sorumlusu açar.", 403)
    company = _party(session, str(body.get("company_party_id") or ""))
    if company["party_type"] != "TUZEL":
        raise MdormError("TARAF", "Temsil edilen taraf tüzel kayıt olmalıdır.", 422)
    firmas = [str(item) for item in company["scope_firma"]]
    if not _sees_company(principal, firmas):
        raise MdormError("KAPSAM", "Başka şirketin temsil kaydı açılamaz.", 403)
    persons = []
    for person_id in body.get("person_party_ids") or []:
        person = _party(session, str(person_id))
        if person["party_type"] != "GERCEK":
            raise MdormError("TARAF", "İmza yetkisi gerçek kişi kaydına bağlanır.", 422)
        if not set(person["scope_firma"]) & set(firmas):
            raise MdormError("KAPSAM", "Başka şirketin kişisi bu temsile bağlanamaz.", 403)
        persons.append(person["id"])
    if len(persons) != len(set(persons)) or not persons:
        raise MdormError("IMZA", "İmzacı listesi boş veya tekrarlı olamaz.", 422)
    mode = str(body.get("signature_mode") or "")
    if mode not in {"TEK", "MUSTEREK"} or (mode == "TEK" and len(persons) != 1) or (mode == "MUSTEREK" and len(persons) < 2):
        raise MdormError("IMZA", "Tek yetki bir kişi, müşterek yetki en az iki kişi ister.", 422)
    valid_from = body.get("valid_from")
    if not isinstance(valid_from, datetime):
        raise MdormError("TARIH", "Yetki başlangıcı saat dilimi taşımalıdır.", 422)
    valid_from = _aware(valid_from, "valid_from")
    valid_to = body.get("valid_to")
    if valid_to is not None:
        valid_to = _aware(valid_to, "valid_to")
    unlimited = body.get("unlimited", False)
    if unlimited is not True and unlimited is not False:
        raise MdormError("LIMIT", "limitsiz doğru veya yanlış olmalıdır.", 422)
    if unlimited and body.get("amount_limit") is not None:
        raise MdormError("LIMIT", "Limitsiz yetkide tutar tavanı olmaz.", 422)
    basis_ref = str(body.get("basis_ref") or "").strip()
    basis_hash = str(body.get("basis_hash") or "").strip()
    source_version = str(body.get("source_version") or "").strip()
    if len(basis_ref) < 3 or len(basis_hash) != 64 or not source_version:
        raise MdormError("DAYANAK", "Yetki dayanağı, kaynak sürümü ve hash zorunludur. Kimlik eşleşmesi dayanak değildir.", 422)
    authority_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO representation_authority (
              id, company_party_id, valid_from, valid_to, signature_mode, basis_ref, basis_hash,
              source_version, scope_note, amount_limit, currency, contract_type, unlimited, scope_firma, scope_sektor,
              created_by, created_at
            ) VALUES (
              :id, :company, :valid_from, :valid_to, :mode, :basis_ref, :basis_hash,
              :source_version, :scope_note, :amount_limit, :currency, :contract_type, :unlimited, :firma, :sektor,
              :actor, :now
            )
            """
        ),
        {
            "id": authority_id,
            "company": company["id"],
            "valid_from": valid_from,
            "valid_to": valid_to,
            "mode": mode,
            "basis_ref": basis_ref,
            "basis_hash": basis_hash,
            "source_version": source_version,
            "scope_note": str(body.get("scope_note") or ""),
            "amount_limit": None if unlimited else body.get("amount_limit"),
            "unlimited": unlimited,
            "currency": body.get("currency"),
            "contract_type": body.get("contract_type"),
            "firma": firmas,
            "sektor": [str(item) for item in company["scope_sektor"]],
            "actor": principal.sub,
            "now": now,
        },
    )
    for person_id in persons:
        session.execute(
            text("INSERT INTO representation_member (authority_id, person_party_id) VALUES (:authority, :person)"),
            {"authority": authority_id, "person": person_id},
        )
    return {"id": authority_id, "kimlik_yetki_degildir": True, "taslak": True}


def cancel_representation(session: Session, principal: Principal, authority_id: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU") and not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Temsil iptalini veri sorumlusu veya ana veri birimi yazar.", 403)
    row = session.execute(text("SELECT id FROM representation_authority WHERE id = :id"), {"id": authority_id}).one_or_none()
    if row is None:
        raise MdormError("YETKI_YOK", "Temsil kaydı yok.", 404)
    session.execute(
        text(
            """
            INSERT INTO representation_cancel (authority_id, cancelled_at, cancelled_by)
            VALUES (:id, :now, :actor)
            ON CONFLICT (authority_id) DO NOTHING
            """
        ),
        {"id": authority_id, "now": _aware(now, "iptal"), "actor": principal.sub},
    )
    return {"id": authority_id, "durum": "IPTAL"}


def add_material(session: Session, principal: Principal, body: dict, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Malzeme kodunu veri sorumlusu açar.", 403)
    source = str(body.get("source_system") or "").strip()
    tenant = str(body.get("tenant") or "").strip()
    code = str(body.get("code") or "").strip()
    kind = str(body.get("kind") or "")
    version = str(body.get("source_version") or "").strip()
    firmas = [str(item) for item in body.get("scope_firma") or []]
    if kind not in {"MAL", "HIZMET"} or not source or not tenant or not code or not version or not firmas:
        raise MdormError("MALZEME", "Kaynak, kiracı, kod, mal veya hizmet türü, sürüm ve şirket kapsamı zorunludur.", 422)
    if not _sees_company(principal, firmas):
        raise MdormError("KAPSAM", "Başka şirketin malzeme kodu açılamaz.", 403)
    material_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO material_source_code (id, source_system, tenant, code, kind, source_version, scope_firma, active)
            VALUES (:id, :source, :tenant, :code, :kind, :version, :firma, :active)
            """
        ),
        {
            "id": material_id,
            "source": source,
            "tenant": tenant,
            "code": code,
            "kind": kind,
            "version": version,
            "firma": firmas,
            "active": bool(body.get("active", True)),
        },
    )
    return {"id": material_id, "kod": code, "kaynak": source, "surum": version, "taslak": True, "sku_eslendi": False}


def bind_library_clause(session: Session, principal: Principal, contract_id: str, library_code: str, excerpt: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU") and not principal.has("HUKUK"):
        raise MdormError("YETKI", "Hüküm bağını veri sorumlusu veya hukuk yazar.", 403)
    exists = session.execute(text("SELECT 1 FROM clause_library WHERE code = :code"), {"code": library_code}).scalar()
    if not exists:
        raise MdormError("MADDE", "Madde kütüphanesinde bu kod yok.", 404)
    clause_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO contract_clause (id, contract_id, clause_no, quote_sha256, excerpt, library_code)
            VALUES (:id, :contract, :no, :sha, :excerpt, :library)
            """
        ),
        {
            "id": clause_id,
            "contract": contract_id,
            "no": library_code,
            "sha": sha256_text(excerpt.strip()),
            "excerpt": excerpt.strip(),
            "library": library_code,
        },
    )
    return {"id": clause_id, "library_code": library_code}


def link_material(session: Session, principal: Principal, contract_id: str, material_id: str, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Sözleşme kalemini veri sorumlusu bağlar.", 403)
    contract = session.execute(
        text(
            """
            SELECT p.scope_firma
            FROM contract_card c
            JOIN party p ON p.id = COALESCE(c.company_party_id, c.party_a)
            WHERE c.id = :id
            """
        ),
        {"id": contract_id},
    ).mappings().one_or_none()
    material = session.execute(
        text("SELECT scope_firma, active, source_system, code, source_version FROM material_source_code WHERE id = :id"),
        {"id": material_id},
    ).mappings().one_or_none()
    if contract is None or material is None:
        raise MdormError("MALZEME", "Sözleşme veya malzeme kodu yok.", 404)
    if not material["active"]:
        raise MdormError("MALZEME", "Pasif kod sözleşmeye bağlanmaz.", 409)
    if not set(material["scope_firma"]) & set(contract["scope_firma"] or []):
        raise MdormError("KAPSAM", "Malzeme kodu bu şirketin kapsamında değil.", 403)
    line_id = _new_id()
    session.execute(
        text("INSERT INTO contract_material_line (id, contract_id, material_id, created_at) VALUES (:id, :contract, :material, :now)"),
        {"id": line_id, "contract": contract_id, "material": material_id, "now": now},
    )
    return {"id": line_id, "material_id": material_id, "kaynak": material["source_system"], "surum": material["source_version"]}


def _authority_row(session: Session, authority_id: str) -> dict:
    row = session.execute(text("SELECT * FROM representation_authority WHERE id = :id"), {"id": authority_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("YETKI_YOK", "Temsil kaydı yok.", 404)
    members = [
        item.person_party_id
        for item in session.execute(
            text("SELECT person_party_id FROM representation_member WHERE authority_id = :id ORDER BY person_party_id"),
            {"id": authority_id},
        )
    ]
    cancelled = session.execute(
        text("SELECT cancelled_at FROM representation_cancel WHERE authority_id = :id"),
        {"id": authority_id},
    ).scalar()
    found = dict(row)
    found["members"] = members
    found["cancelled_at"] = cancelled
    return found


def evaluate_authority(session: Session, authority_id: str, body: dict) -> dict:
    row = _authority_row(session, authority_id)
    legal_at = _aware(body.get("legal_at"), "legal_at")
    signers = [str(item) for item in body.get("signer_party_ids") or []]
    closed = {"uygun": False, "hukuk_kapisi": "ACIK", "imza_gecerliligi": "KONTROL_EDILMEDI"}
    if len(signers) != len(set(signers)):
        return {**closed, "kod": "IMZA", "kombinasyon": "TEKRAR"}
    if row["cancelled_at"] is not None and row["cancelled_at"] <= legal_at:
        return {**closed, "kod": "IPTAL", "kombinasyon": "YOK"}
    if legal_at < row["valid_from"]:
        return {**closed, "kod": "TARIH", "kombinasyon": "ERKEN"}
    if row["valid_to"] is None:
        return {**closed, "kod": "REVIEW", "kombinasyon": "TARIH_BELIRSIZ"}
    if legal_at >= row["valid_to"]:
        return {**closed, "kod": "TARIH", "kombinasyon": "SONA_ERDI"}
    stored_type = str(row["contract_type"] or "").strip()
    requested_raw = body.get("contract_type")
    requested_type = "" if requested_raw is None else str(requested_raw).strip()
    if stored_type and requested_type != stored_type:
        return {**closed, "kod": "KAPSAM", "kombinasyon": "TUR"}
    if requested_type and not stored_type:
        return {**closed, "kod": "KAPSAM", "kombinasyon": "TUR"}
    amount = body.get("amount")
    unlimited = bool(row.get("unlimited"))
    if unlimited and row["amount_limit"] is not None:
        return {**closed, "kod": "LIMIT", "kombinasyon": "CELISKILI"}
    if amount is not None and not unlimited and row["amount_limit"] is None:
        return {**closed, "kod": "LIMIT", "kombinasyon": "BILINMIYOR"}
    if row["amount_limit"] is not None:
        if not row["currency"] or str(body.get("currency") or "") != row["currency"]:
            return {**closed, "kod": "REVIEW", "kombinasyon": "PARA"}
        if amount is None or float(amount) > float(row["amount_limit"]):
            return {**closed, "kod": "LIMIT", "kombinasyon": "TUTAR"}
    required = set(row["members"])
    if row["signature_mode"] == "TEK":
        ok = signers == list(row["members"])
    else:
        ok = set(signers) == required and len(signers) == len(required)
    if not ok:
        return {**closed, "kod": "IMZA", "kombinasyon": "EKSIK"}
    return {**closed, "kod": "KOMBINASYON", "kombinasyon": "TAMAM", "kimlik_yetki_degildir": True}


def _identity_map(session: Session, person_ids: list[str]) -> dict:
    found = {}
    for person_id in person_ids:
        row = session.execute(
            text(
                """
                SELECT status, synthetic FROM verification_observation
                WHERE subject_ref = :id AND purpose = 'KISI'
                ORDER BY observed_at DESC
                LIMIT 1
                """
            ),
            {"id": person_id},
        ).mappings().one_or_none()
        if row is None:
            found[person_id] = {"durum": "NOT_CONFIGURED", "sentetik": False, "resmi_kanit": False}
        else:
            found[person_id] = {"durum": row["status"], "sentetik": bool(row["synthetic"]), "resmi_kanit": False}
    return found


def seal_snapshot(session: Session, principal: Principal, contract_id: str, authority_id: str, body: dict, now: datetime) -> dict:
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "İmza anını açandan ayrı ana veri birimi mühürler. Hukuki geçerlilik iddiası değildir.", 403)
    evaluation = evaluate_authority(session, authority_id, body)
    if evaluation.get("kombinasyon") != "TAMAM":
        raise MdormError("IMZA", "İmza kombinasyonu tamam değil. Anıt yazılmadı.", 409)
    row = _authority_row(session, authority_id)
    if principal.sub == row["created_by"]:
        raise MdormError("DORT_GOZ", "Temsil kaydını açan imza anını mühürleyemez.", 403)
    contract = session.execute(
        text("SELECT id, status, party_a, company_party_id FROM contract_card WHERE id = :id"),
        {"id": contract_id},
    ).mappings().one_or_none()
    if contract is None:
        raise MdormError("SOZLESME_YOK", "Sözleşme kartı yok.", 404)
    company_side = contract["company_party_id"] or contract["party_a"]
    if row["company_party_id"] != company_side:
        raise MdormError("KAPSAM", "Yetkinin şirketi sözleşmenin şirket tarafı değil. Anıt yazılmadı.", 403)
    observed_at = _aware(now, "gozlem")
    legal_at = _aware(body.get("legal_at"), "legal_at")
    identity = _identity_map(session, list(row["members"]))
    sealed = {
        "company_party_id": row["company_party_id"],
        "person_party_ids": list(row["members"]),
        "basis_hash": str(row["basis_hash"]).strip(),
        "source_version": row["source_version"],
        "scope_note": row["scope_note"],
        "valid_from": row["valid_from"].isoformat(),
        "valid_to": row["valid_to"].isoformat() if row["valid_to"] else None,
        "amount_limit": str(row["amount_limit"]) if row["amount_limit"] is not None else None,
        "currency": row["currency"],
        "contract_type": row["contract_type"],
        "identity_status": identity,
        "hukuk_kapisi": "ACIK",
        "imza_gecerliligi": "KONTROL_EDILMEDI",
        "observed_at": observed_at.isoformat(),
        "legal_at": legal_at.isoformat(),
    }
    digest = sha256_text(canonical(sealed))
    snapshot_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO signature_snapshot (id, contract_id, authority_id, observed_at, legal_at, body, body_hash, sealed_by)
            VALUES (:id, :contract, :authority, :observed, :legal, :body, :digest, :actor)
            """
        ),
        {
            "id": snapshot_id,
            "contract": contract_id,
            "authority": authority_id,
            "observed": observed_at,
            "legal": legal_at,
            "body": Jsonb(sealed),
            "digest": digest,
            "actor": principal.sub,
        },
    )
    return {"id": snapshot_id, "body_hash": digest, "sozlesme_durumu": contract["status"], "hukuk_kapisi": "ACIK", "identity_status": identity}


def read_snapshot(session: Session, snapshot_id: str) -> dict:
    row = session.execute(text("SELECT body, body_hash FROM signature_snapshot WHERE id = :id"), {"id": snapshot_id}).mappings().one()
    return {"id": snapshot_id, "body": row["body"], "body_hash": str(row["body_hash"]).strip()}


def record_observation(session: Session, result: dict, subject_ref: str, now: datetime) -> dict:
    if result.get("resmi_kanit") is True or (result.get("durum") == "MATCH" and not result.get("sentetik")):
        raise MdormError("RESMI_KANIT", "Kapalı taşıma resmi kanıt yazamaz.", 409)
    if any(key in result for key in _PII):
        raise MdormError("PII", "Doğrulama kaydı ham kimlik taşımaz.", 422)
    observation_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO verification_observation (
              id, purpose, provider, status, synthetic, official_proof, evidence_hash, reason_code, observed_at, subject_ref
            ) VALUES (
              :id, :purpose, :provider, :status, :synthetic, false, :evidence, :reason, :now, :subject
            )
            """
        ),
        {
            "id": observation_id,
            "purpose": result["amac"],
            "provider": result["saglayici"],
            "status": result["durum"],
            "synthetic": bool(result["sentetik"]),
            "evidence": sha256_text(canonical({k: result[k] for k in ("durum", "saglayici", "gerekce")})),
            "reason": result["gerekce"],
            "now": _aware(now, "gozlem"),
            "subject": subject_ref,
        },
    )
    return {"id": observation_id, "resmi_kanit": False, "durum": result["durum"]}


def observe_company(session: Session, request: dict, subject_ref: str, now: datetime) -> dict:
    result = verify_company(request, allow_synthetic=bool(request.get("allow_synthetic")))
    stored = record_observation(session, result, subject_ref, now)
    return {**result, "kayit": stored["id"]}


def observe_person(session: Session, request: dict, subject_ref: str, now: datetime) -> dict:
    result = verify_person(request, allow_synthetic=bool(request.get("allow_synthetic")))
    stored = record_observation(session, result, subject_ref, now)
    return {**result, "kayit": stored["id"]}


def accept_event(session: Session, body: dict, now: datetime) -> dict:
    key = str(body.get("idempotency_key") or "").strip()
    content = body.get("content")
    if not key or not isinstance(content, dict):
        raise MdormError("OLAY", "Olay anahtarı ve içerik zorunludur.", 422)
    digest = sha256_text(canonical(content))
    subject = str(body.get("subject_ref") or "")
    sequence = body.get("source_sequence")
    same = session.execute(
        text("SELECT id, status FROM integration_message WHERE idempotency_key = :key AND content_hash = :hash"),
        {"key": key, "hash": digest},
    ).one_or_none()
    if same:
        return {"id": same.id, "durum": same.status, "yineleme": True, "uygulandi": False}
    other = session.execute(
        text("SELECT 1 FROM integration_message WHERE idempotency_key = :key AND content_hash <> :hash"),
        {"key": key, "hash": digest},
    ).scalar()
    if other:
        raise MdormError("IDEMPOTENCY_CATISMA", "Aynı olay anahtarı farklı içerikle kullanılamaz.", 409)
    status = "KABUL"
    if sequence is not None:
        last = session.execute(
            text(
                """
                SELECT max(source_sequence) FROM integration_message
                WHERE subject_ref = :subject AND status = 'KABUL' AND source_sequence IS NOT NULL
                """
            ),
            {"subject": subject},
        ).scalar()
        if last is not None and int(sequence) < int(last):
            status = "SIRASIZ"
    if status == "KABUL" and body.get("party_id"):
        exists = session.execute(text("SELECT 1 FROM party WHERE id = :id"), {"id": body["party_id"]}).scalar()
        if not exists:
            status = "OLU_MEKTUP"
    message_id = _new_id()
    session.execute(
        text(
            """
            INSERT INTO integration_message (
              id, idempotency_key, content_hash, source_sequence, correlation_id, subject_ref, status, payload, received_at
            ) VALUES (
              :id, :key, :hash, :sequence, :correlation, :subject, :status, :payload, :now
            )
            """
        ),
        {
            "id": message_id,
            "key": key,
            "hash": digest,
            "sequence": sequence,
            "correlation": str(body.get("correlation_id") or ""),
            "subject": subject,
            "status": status,
            "payload": Jsonb(content),
            "now": _aware(now, "olay"),
        },
    )
    return {"id": message_id, "durum": status, "yineleme": False, "uygulandi": False, "correlation_id": str(body.get("correlation_id") or "")}


def draft_event_map() -> dict:
    return {"durum": "TASLAK", "onay": False, "uygulandi": False, "esleme": list(_EVENT_DRAFT)}


def nexus_view(party: dict) -> dict:
    hidden = {key: value for key, value in party.items() if key not in _PII and key != "title_raw"}
    return {
        "party_id": party.get("id"),
        "party_type": party.get("party_type"),
        "status": party.get("status"),
        "scope_firma": list(party.get("scope_firma") or []),
        "yazma": False,
        "gorunen": hidden,
    }


def nexus_propose(principal: Principal, body: dict) -> dict:
    if not principal.has("SVC_NEXUS"):
        raise MdormError("YETKI", "Nexus önerisini yalnız servis hesabı taşır.", 403)
    action = str(body.get("eylem") or "ONERI")
    if action in {"YAYIN", "ERP_YAZ", "ANAVERI_YAZ"}:
        raise MdormError("NEXUS_YAZMA", "Nexus yayınlamaz ve ERP yazmaz.", 403)
    return {
        "durum": "ONERI",
        "uygulandi": False,
        "onay_gerekir": True,
        "correlation_id": body.get("correlation_id"),
        "party_id": body.get("party_id"),
        "yazma": False,
    }


def intake_clm(body: dict) -> dict:
    event_type = str(body.get("event_type") or "")
    known = {item["clm"] for item in _EVENT_DRAFT}
    if event_type not in known:
        return {"durum": "UNMAPPED", "uygulandi": False, "taslak": True, "sozlesme": CONTRACT_DRAFT}
    return {"durum": "TASLAK_ESLEME", "uygulandi": False, "taslak": True, "event_type": event_type, "sozlesme": CONTRACT_DRAFT}
