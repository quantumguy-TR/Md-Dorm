"""Sözleşme türü ve madde kütüphanesi. Hukuki görüş değildir.

Kodlar kaynak sayfasının satır sırasından üretilir. Yeniden yükleme aynı kayıtları çoğaltmaz.
"""

from __future__ import annotations

import json
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

_PATH = Path(__file__).resolve().parent / "data" / "sozlesme_taksonomi.json"


def load_taxonomy() -> dict:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def import_taxonomy(session: Session) -> dict:
    data = load_taxonomy()
    version = data["catalog_version"]
    digest = data["source_sha256"]
    for item in data["types"]:
        session.execute(
            text(
                """
                INSERT INTO contract_type (
                  code, name_tr, name_en, party_roles, party_roles_text, legal_basis, catalog_version, source_sha256
                ) VALUES (
                  :code, :name_tr, :name_en, :roles, :roles_text, :basis, :version, :sha
                )
                ON CONFLICT (code) DO UPDATE SET
                  name_tr = EXCLUDED.name_tr,
                  name_en = EXCLUDED.name_en,
                  party_roles = EXCLUDED.party_roles,
                  party_roles_text = EXCLUDED.party_roles_text,
                  legal_basis = EXCLUDED.legal_basis,
                  catalog_version = EXCLUDED.catalog_version,
                  source_sha256 = EXCLUDED.source_sha256
                """
            ),
            {
                "code": item["code"],
                "name_tr": item["name_tr"],
                "name_en": item["name_en"],
                "roles": Jsonb(item["party_roles"]),
                "roles_text": item["party_roles_text"],
                "basis": item["legal_basis"],
                "version": version,
                "sha": digest,
            },
        )
        session.execute(
            text(
                """
                INSERT INTO configurable_value (list_code, value_code, label)
                VALUES ('SOZLESME_TURU', :code, :label)
                ON CONFLICT (list_code, value_code) DO UPDATE SET label = EXCLUDED.label
                """
            ),
            {"code": item["code"], "label": item["name_tr"]},
        )
    for item in data["clauses"]:
        session.execute(
            text(
                """
                INSERT INTO clause_library (code, title_tr, title_en, control_text, catalog_version, source_sha256)
                VALUES (:code, :title_tr, :title_en, :control, :version, :sha)
                ON CONFLICT (code) DO UPDATE SET
                  title_tr = EXCLUDED.title_tr,
                  title_en = EXCLUDED.title_en,
                  control_text = EXCLUDED.control_text,
                  catalog_version = EXCLUDED.catalog_version,
                  source_sha256 = EXCLUDED.source_sha256
                """
            ),
            {
                "code": item["code"],
                "title_tr": item["title_tr"],
                "title_en": item["title_en"],
                "control": item["control_text"],
                "version": version,
                "sha": digest,
            },
        )
    for item in data["matrix"]:
        session.execute(
            text(
                """
                INSERT INTO contract_type_clause (type_code, clause_code, software_control, catalog_version)
                VALUES (:type_code, :clause_code, :control, :version)
                ON CONFLICT (type_code, clause_code) DO UPDATE SET
                  software_control = EXCLUDED.software_control,
                  catalog_version = EXCLUDED.catalog_version
                """
            ),
            {
                "type_code": item["type_code"],
                "clause_code": item["clause_code"],
                "control": item["software_control"],
                "version": version,
            },
        )
    counts = {
        "tur": session.execute(text("SELECT count(*) FROM contract_type")).scalar(),
        "madde": session.execute(text("SELECT count(*) FROM clause_library")).scalar(),
        "matris": session.execute(text("SELECT count(*) FROM contract_type_clause")).scalar(),
        "katalog": session.execute(
            text("SELECT count(*) FROM configurable_value WHERE list_code = 'SOZLESME_TURU' AND value_code LIKE 'CT-%'")
        ).scalar(),
    }
    return {"yeniden": True, "kaynak_sha256": digest, "surum": version, **counts}


def check_party_roles(session: Session, type_code: str, presented: list[str]) -> dict:
    row = session.execute(text("SELECT party_roles, legal_basis FROM contract_type WHERE code = :code"), {"code": type_code}).one_or_none()
    if row is None:
        return {"uygun": False, "kod": "TUR_YOK", "hukuki_gorus": False}
    expected = list(row.party_roles)
    got = [str(item).strip() for item in presented]
    return {
        "uygun": sorted(expected) == sorted(got) and len(expected) == len(got),
        "beklenen": expected,
        "verilen": got,
        "dayanak_bilgi": row.legal_basis,
        "hukuki_gorus": False,
    }


def review_required_clauses(session: Session, contract_id: str) -> dict:
    contract = session.execute(text("SELECT type_code FROM contract_card WHERE id = :id"), {"id": contract_id}).one_or_none()
    if contract is None:
        return {"durum": "REVIEW", "karar": False, "eksik": [], "mesaj": "Sözleşme yok."}
    required = [
        row.clause_code
        for row in session.execute(
            text("SELECT clause_code FROM contract_type_clause WHERE type_code = :code ORDER BY clause_code"),
            {"code": contract.type_code},
        )
    ]
    present = {
        row.library_code
        for row in session.execute(
            text("SELECT library_code FROM contract_clause WHERE contract_id = :id AND library_code IS NOT NULL"),
            {"id": contract_id},
        )
        if row.library_code
    }
    missing = [code for code in required if code not in present]
    return {
        "durum": "TAMAM" if not missing else "REVIEW",
        "karar": False,
        "eksik": missing,
        "zorunlu": len(required),
        "hukuki_gorus": False,
    }
