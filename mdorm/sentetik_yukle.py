"""Sentetik ana veri yükü. DEV ve TEST. Canlı çağrı ve kutu yayını yoktur.

Kimlikler SENTETIK-TCKN/VKN/MERSIS-##### biçimindedir. Gerçek numara üretilmez.
Satır adı SENTETİK ile başlar. İkinci çalıştırma aynı kodu yazmaz.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.errors import MdormError
from mdorm.security import Principal, fixture_by_position
from mdorm.validators import sentetik_kimlik

ADET = 5
GUN = "2026-01-01"
_KATALOG = Path(__file__).resolve().parent / "data" / "katalog_0197.json"
_YAZAN = "POZ-MDM-UZMAN-01"
_ONAY = "POZ-MDM-KONTROL-01"
_YON_A = "POZ-VERI-YON-01"
_YON_B = "POZ-VERI-YON-02"


def _ad(value: str) -> str:
    return " ".join(str(value).replace("\n", " ").split())


def planla() -> list[dict]:
    katalog = json.loads(_KATALOG.read_text(encoding="utf-8"))
    return [
        {"alan": _ad(alan["ad"]), "sira": alan["sira"], "oge": _ad(oge), "adet": ADET}
        for alan in katalog["alanlar"]
        for oge in alan["ogeler"]
    ]


def prod_mu() -> bool:
    return os.environ.get("MDORM_ENV") == "PROD"


def _kisi(kod: str) -> Principal:
    item = fixture_by_position(kod)
    return Principal(
        sub=item["sub"],
        position_code=item["position_code"],
        position_title=item["position_title"],
        roles=tuple(item["roles"]),
        sektor=tuple(item["sektor"]),
        firma=tuple(item["firma"]),
    )


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


def _isaret(session: Session, tablo: str, kimlik: str | None, kisi: Principal | None = None) -> None:
    if not kimlik:
        return
    from mdorm.altin_aday import _istek
    from sqlalchemy.exc import DBAPIError

    _istek(session, kisi or _kisi(_YAZAN))
    try:
        session.execute(text("SELECT mdorm_sentetik_isaret(:t, :k)"), {"t": tablo, "k": kimlik})
    except DBAPIError as exc:
        metin = str(getattr(exc, "orig", exc))
        if "sentetik etiket" in metin:
            raise MdormError(
                "SENTETIK",
                "SOZLESME_TURU/SENTETIK katalog değeri başka etiketle duruyor. Üstüne yazılmadı.",
                409,
            ) from exc
        if "sentetik onayli" in metin:
            raise MdormError("SENTETIK", "Onaylı kayıt bu işlemde doğmadığı için işaretlenemez.", 409) from exc
        raise MdormError("SENTETIK", "Sentetik bayrak yazılamadı.", 409) from exc


def _bul(session: Session, tablo: str, sutun: str, deger: str) -> str | None:
    return session.execute(text(f"SELECT id FROM {tablo} WHERE {sutun} = :d LIMIT 1"), {"d": deger}).scalar()


def _master(session: Session, tablo: str, varlik: str, sutunlar: tuple[str, ...], govde: dict, anahtar: str, anahtar_sutun: str) -> tuple[str, bool]:
    from mdorm.anaveri import approve_master, create_master

    var = _bul(session, tablo, anahtar_sutun, govde[anahtar_sutun] if anahtar_sutun in govde else anahtar)
    if var:
        durum = session.execute(text(f"SELECT status FROM {tablo} WHERE id = :id"), {"id": var}).scalar()
        if durum == "TASLAK":
            approve_master(session, table=tablo, entity_type=varlik, row_id=var, principal=_kisi(_ONAY), now=_simdi())
        _isaret(session, tablo, var)
        return var, False
    yazan = _kisi(_YAZAN)
    acilan = create_master(
        session,
        table=tablo,
        entity_type=varlik,
        payload=govde,
        principal=yazan,
        now=_simdi(),
        columns=sutunlar,
    )
    approve_master(session, table=tablo, entity_type=varlik, row_id=acilan["id"], principal=_kisi(_ONAY), now=_simdi())
    _isaret(session, tablo, acilan["id"])
    return acilan["id"], True


def _parti(session: Session, sira: int, tur: str, unvan: str, *, grup: bool) -> tuple[str, bool]:
    from mdorm.party import create_change_request, decide_approval, submit_change_request

    kimlik_turu = "TCKN" if tur == "GERCEK" else "VKN"
    deger = sentetik_kimlik(kimlik_turu, sira)
    var = session.execute(
        text(
            """
            SELECT p.id FROM party p
            JOIN party_identifier i ON i.party_id = p.id
            WHERE i.id_value = :deger AND i.active
            """
        ),
        {"deger": deger},
    ).scalar()
    if var:
        baslik = session.execute(text("SELECT title_raw FROM party WHERE id = :id"), {"id": var}).scalar()
        if not str(baslik or "").startswith("SENTETİK"):
            if sira >= 40000:
                raise MdormError("SENTETIK", "Ayrılmış kimlik başka kayıtta.", 409)
            return _parti(session, 40000 + sira, tur, unvan, grup=grup)
        if grup:
            _grup(session, deger)
            session.execute(text("SELECT mdorm_grup_ici_esle(:id)"), {"id": var})
        _isaret(session, "party", var)
        _cocuk(session, var)
        return var, False
    kimlikler = [{"id_type": kimlik_turu, "id_value": deger, "country": "TR"}]
    if tur == "TUZEL":
        kimlikler.append({"id_type": "MERSIS", "id_value": sentetik_kimlik("MERSIS", sira), "country": "TR"})
    govde = {
        "entity_type": "party",
        "change_type": 2,
        "channel": "UYGULAMA",
        "source": "KULLANICI",
        "payload": {
            "party_type": tur,
            "title_raw": unvan,
            "country": "TR",
            "data_class": "KISISEL" if tur == "GERCEK" else "IC",
            "scope_firma": ["702"],
            "scope_sektor": ["04"],
            "identifiers": kimlikler,
            "roles": ["MUSTERI"] if tur == "TUZEL" else [],
            "valid_from": GUN,
        },
    }
    if grup:
        _grup(session, deger)
    yazan = _kisi(_YAZAN)
    talep = create_change_request(session, yazan, govde, _simdi(), "sentetik-yukle")
    gonder = submit_change_request(session, yazan, talep["id"], _simdi())
    decide_approval(session, _kisi(_ONAY), gonder["gorev"], "ONAY", "Sentetik ana veri onayi", _simdi(), "sentetik-yukle")
    kayit = session.execute(
        text("SELECT party_id FROM party_identifier WHERE id_value = :deger AND active"),
        {"deger": deger},
    ).scalar()
    if grup:
        session.execute(text("SELECT mdorm_grup_ici_esle(:id)"), {"id": kayit})
    _isaret(session, "party", kayit)
    _cocuk(session, kayit)
    return kayit, True


def _grup(session: Session, vkn: str) -> None:
    from mdorm.grup_sirket import onayla

    ozet = hashlib.sha256(vkn.encode("ascii")).hexdigest()
    var = session.execute(
        text("SELECT id, durum FROM grup_sirket WHERE vkn_ozet = :o AND durum = 'YAYINDA'"),
        {"o": ozet},
    ).first()
    if var:
        _isaret(session, "grup_sirket", var.id if hasattr(var, "id") else var[0], _kisi(_YON_A))
        return
    kayit = session.execute(
        text("SELECT mdorm_grup_oner(:ozet, :oneren, :gerekce, false, :now)"),
        {
            "ozet": ozet,
            "oneren": _kisi(_YON_A).sub,
            "gerekce": "SENTETİK grup listesi",
            "now": _simdi(),
        },
    ).scalar()
    onayla(session, _kisi(_YON_B), kayit, _simdi())
    _isaret(session, "grup_sirket", kayit, _kisi(_YON_A))


def _katalog_tur(session: Session) -> None:
    from mdorm.masterdata import add_catalog_value

    var = session.execute(
        text("SELECT 1 FROM configurable_value WHERE list_code = 'SOZLESME_TURU' AND value_code = 'SENTETIK'"),
    ).scalar()
    if var:
        _isaret(session, "configurable_value", "SENTETIK")
        return
    add_catalog_value(session, _kisi(_ONAY), "SOZLESME_TURU", "SENTETIK", "SENTETİK sözleşme türü")
    _isaret(session, "configurable_value", "SENTETIK")


def _sozlesme(session: Session, kod: str, sol: str, sag: str) -> tuple[str, bool]:
    from mdorm.sozlesme_kart import approve_contract_card, create_contract_card

    var = _bul(session, "contract_card", "code", kod)
    if var:
        durum = session.execute(text("SELECT status FROM contract_card WHERE id = :id"), {"id": var}).scalar()
        if durum == "TASLAK":
            approve_contract_card(session, var, _kisi(_ONAY), _simdi())
        _isaret(session, "contract_card", var)
        return var, False
    acilan = create_contract_card(
        session,
        {"id": kod, "code": kod, "party_a": sol, "party_b": sag, "type_code": "SENTETIK", "valid_from": GUN},
        _kisi(_YAZAN),
        _simdi(),
    )
    approve_contract_card(session, acilan["id"], _kisi(_ONAY), _simdi())
    _isaret(session, "contract_card", acilan["id"])
    return acilan["id"], True


def _temsil(session: Session, kod: str, sirket: str, kisi: str) -> str:
    from mdorm.clmprep import add_representation

    var = session.execute(
        text("SELECT id FROM representation_authority WHERE basis_ref = :k"),
        {"k": kod},
    ).scalar()
    if var:
        _isaret(session, "representation_authority", var)
        return var
    ozet = hashlib.sha256(kod.encode("ascii")).hexdigest()
    acilan = add_representation(
        session,
        _kisi(_YAZAN),
        {
            "company_party_id": sirket,
            "person_party_ids": [kisi],
            "signature_mode": "TEK",
            "valid_from": datetime(2026, 1, 1, tzinfo=timezone.utc),
            "unlimited": True,
            "basis_ref": kod,
            "basis_hash": ozet,
            "source_version": "SENTETIK-1",
            "scope_note": "SENTETİK temsil",
        },
        _simdi(),
    )
    _isaret(session, "representation_authority", acilan["id"])
    return acilan["id"]


def _yukleyici_rol(session: Session) -> None:
    kim = session.execute(text("SELECT current_user")).scalar()
    if kim == "mdorm_loader":
        return
    session.execute(text("SET LOCAL ROLE mdorm_loader"))


def yukleyici_oturum():
    from mdorm.db import make_engine, make_session_factory

    url = os.environ.get("MDORM_DATABASE_URL_OWNER") or ""
    if not url:
        raise MdormError("SENTETIK", "Sentetik yük sahip bağlantısı ister.", 403)
    return make_session_factory(make_engine(url))()


def _cocuk(session: Session, party_id: str) -> None:
    for satir in session.execute(
        text("SELECT party_id, id_type, country FROM party_identifier WHERE party_id = :id"),
        {"id": party_id},
    ):
        _isaret(session, "party_identifier", f"{satir.party_id}|{satir.id_type}|{str(satir.country).strip()}")
    for satir in session.execute(text("SELECT party_id, role_type FROM party_role WHERE party_id = :id"), {"id": party_id}):
        _isaret(session, "party_role", f"{satir.party_id}|{satir.role_type}")
    for satir in session.execute(
        text("SELECT party_id, firma_no, sektor FROM party_company_link WHERE party_id = :id"),
        {"id": party_id},
    ):
        _isaret(session, "party_company_link", f"{satir.party_id}|{satir.firma_no}|{str(satir.sektor).strip()}")
    if session.execute(text("SELECT 1 FROM altin_yasam WHERE party_id = :id"), {"id": party_id}).scalar():
        _isaret(session, "altin_yasam", party_id)
    for kimlik in session.execute(text("SELECT id FROM altin_yasam_iz WHERE party_id = :id"), {"id": party_id}).scalars():
        _isaret(session, "altin_yasam_iz", kimlik)


def yukle(session: Session) -> dict:
    if prod_mu():
        raise MdormError("PROD", "PROD ortamında sentetik yükleme kapalıdır.", 403)
    _yukleyici_rol(session)
    yazilan = 0
    _katalog_tur(session)
    grup, yeni = _parti(session, 1, "TUZEL", "SENTETİK Grup Şirketi 01", grup=True)
    yazilan += int(yeni)
    tuzel = [grup]
    for n in range(2, ADET + 1):
        kayit, yeni = _parti(session, n, "TUZEL", f"SENTETİK Tüzel {n:02d}", grup=False)
        tuzel.append(kayit)
        yazilan += int(yeni)
    gercek = []
    for n in range(1, ADET + 1):
        kayit, yeni = _parti(session, n, "GERCEK", f"SENTETİK Kişi {n:02d}", grup=False)
        gercek.append(kayit)
        yazilan += int(yeni)
    taraf = []
    for n in range(1, ADET + 1):
        kayit, yeni = _parti(session, 100 + n, "TUZEL", f"SENTETİK Taraf {n:02d}", grup=False)
        taraf.append(kayit)
        yazilan += int(yeni)

    org, yeni = _master(
        session, "org_unit", "org_unit",
        ("code", "title", "valid_from", "valid_to"),
        {"code": "SENTETIK-ORG-01", "title": "SENTETİK Organizasyon 01", "valid_from": GUN},
        "SENTETIK-ORG-01", "code",
    )
    yazilan += int(yeni)
    ortak = tuzel[1]

    def ek(tablo, varlik, sutun, govde, anahtar, kolon):
        nonlocal yazilan
        _, yeni_mi = _master(session, tablo, varlik, sutun, govde, anahtar, kolon)
        yazilan += int(yeni_mi)
        return _

    bankalar = []
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-BNK-{n:02d}"
        bankalar.append(ek("bank_master", "bank_master", ("code", "name", "valid_from", "valid_to"), {"code": kod, "name": f"SENTETİK Banka {n:02d}", "valid_from": GUN}, kod, "code"))
    for n in range(1, ADET + 1):
        ek("collection_channel", "collection_channel", ("bank_id", "party_id", "kind", "name", "valid_from", "valid_to"), {"bank_id": bankalar[n - 1], "party_id": ortak, "kind": "ONLINE", "name": f"SENTETİK tahsilat kanalı {n:02d}", "valid_from": GUN}, f"SENTETİK tahsilat kanalı {n:02d}", "name")
        ek("collection_channel", "collection_channel", ("bank_id", "party_id", "kind", "name", "valid_from", "valid_to"), {"bank_id": bankalar[n - 1], "party_id": ortak, "kind": "ONLINE", "name": f"SENTETİK online tahsilat {n:02d}", "valid_from": GUN}, f"SENTETİK online tahsilat {n:02d}", "name")
        ek("collection_channel", "collection_channel", ("bank_id", "party_id", "kind", "name", "valid_from", "valid_to"), {"bank_id": bankalar[n - 1], "party_id": ortak, "kind": "DBS", "name": f"SENTETİK DBS {n:02d}", "valid_from": GUN}, f"SENTETİK DBS {n:02d}", "name")
        ek("collection_channel", "collection_channel", ("bank_id", "party_id", "kind", "name", "valid_from", "valid_to"), {"bank_id": bankalar[n - 1], "party_id": ortak, "kind": "POS", "name": f"SENTETİK POS {n:02d}", "valid_from": GUN}, f"SENTETİK POS {n:02d}", "name")
        ek("cash_position", "cash_position", ("party_id", "reference_code", "currency", "valid_from", "valid_to"), {"party_id": ortak, "reference_code": f"SENTETIK-NAK-{n:02d}", "currency": "TRY", "valid_from": GUN}, f"SENTETIK-NAK-{n:02d}", "reference_code")
    teminat, ipotek = [], []
    for n, kind, kova, onek in (
        (None, "TEMINAT_MEKTUBU", teminat, "TM"),
        (None, "IPOTEK", ipotek, "IP"),
        (None, "CEK", None, "CEK"),
        (None, "SENET", None, "SEN"),
    ):
        for n in range(1, ADET + 1):
            kod = f"SENTETIK-{onek}-{n:02d}"
            kayit = ek(
                "finance_instrument", "finance_instrument",
                ("kind", "party_id", "reference_code", "amount", "currency", "valid_from", "valid_to"),
                {"kind": kind, "party_id": ortak, "reference_code": kod, "amount": "100.00", "currency": "TRY", "valid_from": GUN},
                kod, "reference_code",
            )
            if kova is not None:
                kova.append(kayit)
    for n in range(1, ADET + 1):
        ek("cost_snapshot", "cost_snapshot", ("party_id", "title", "amount", "currency", "valid_from", "valid_to"), {"party_id": ortak, "title": f"SENTETİK canlı maliyet {n:02d}", "amount": "10.00", "currency": "TRY", "valid_from": GUN}, f"SENTETİK canlı maliyet {n:02d}", "title")
    kok = None
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-FYT-{n:02d}"
        kayit = ek(
            "price_node", "price_node",
            ("parent_id", "code", "title", "amount", "currency", "valid_from", "valid_to"),
            {"parent_id": kok, "code": kod, "title": f"SENTETİK fiyat düğümü {n:02d}", "amount": "5.00", "currency": "TRY", "valid_from": GUN},
            kod, "code",
        )
        if kok is None:
            kok = kayit
    for n in range(1, ADET + 1):
        ek("quality_standard", "quality_standard", ("party_id", "standard_code", "expires_on", "valid_from", "valid_to"), {"party_id": ortak, "standard_code": f"SENTETIK-ISO-{n:02d}", "expires_on": "2027-12-31", "valid_from": GUN}, f"SENTETIK-ISO-{n:02d}", "standard_code")
    markalar = ("Tuvtürk", "Shell", "Total", "BYD", "Jaecco", "FIAT", "Jeep", "Alfa Romeo", "Opel", "Citroen", "DS", "Peugeot")
    for marka in markalar:
        for n in range(1, ADET + 1):
            kod = f"SENTETIK-{marka[:4].upper()}-{n:02d}"
            ek("brand", "brand", ("code", "name", "valid_from", "valid_to"), {"code": kod, "name": f"SENTETİK {marka} {n:02d}", "valid_from": GUN}, kod, "code")
    for n, kind in enumerate(("AKARYAKIT", "GES"), start=1):
        for i in range(1, ADET + 1):
            kod = f"SENTETIK-LOK-{kind[:3]}-{i:02d}"
            ek(
                "location", "location",
                ("code", "city", "district", "location_kind"),
                {"code": kod, "city": "SENTETİK Şehir", "district": f"SENTETİK İlçe {i:02d}", "location_kind": kind, "scope_sektor": ["04"], "scope_firma": ["702"]},
                kod, "code",
            )
    lok = _bul(session, "location", "code", "SENTETIK-LOK-AKA-01")
    for kind, ad in (("KARGO", "kargo"), ("NAKLIYE", "nakliye"), ("NAVLUN", "navlun"), ("DEPO_ICI", "depo"), ("SATINALMA", "satınalma"), ("SATIS", "satış")):
        for n in range(1, ADET + 1):
            ek("logistics_service", "logistics_service", ("party_id", "kind", "title", "valid_from", "valid_to"), {"party_id": ortak, "kind": kind, "title": f"SENTETİK {ad} {n:02d}", "valid_from": GUN}, f"SENTETİK {ad} {n:02d}", "title")
    for yon in ("ITHALAT", "IHRACAT"):
        for n in range(1, ADET + 1):
            kod = f"SENTETIK-{yon[:3]}-{n:02d}"
            ek("customs_file", "customs_file", ("direction", "broker_party_id", "gtip_code", "material_code", "valid_from", "valid_to"), {"direction": yon, "broker_party_id": ortak, "gtip_code": kod, "material_code": f"SENTETIK-MAL-{n:02d}", "valid_from": GUN}, kod, "gtip_code")
    for kind in ("ISG", "CEVRE", "TEKNOLOJI", "TEMIZLIK"):
        for n in range(1, ADET + 1):
            ek("shared_service", "shared_service", ("kind", "title", "org_unit_id", "location_id", "valid_from", "valid_to"), {"kind": kind, "title": f"SENTETİK {kind} {n:02d}", "org_unit_id": org, "location_id": lok, "valid_from": GUN}, f"SENTETİK {kind} {n:02d}", "title")
    pozisyon = []
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-POZ-{n:02d}"
        pozisyon.append(ek("hr_position", "hr_position", ("code", "title", "org_unit_id", "valid_from", "valid_to"), {"code": kod, "title": f"SENTETİK pozisyon {n:02d}", "org_unit_id": org, "valid_from": GUN}, kod, "code"))
    calisan = []
    for n in range(1, ADET + 1):
        calisan.append(ek("hr_employee", "hr_employee", ("party_id", "position_id", "valid_from", "valid_to"), {"party_id": gercek[n - 1], "position_id": pozisyon[n - 1], "valid_from": GUN}, gercek[n - 1], "party_id"))
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-EGT-{n:02d}"
        ek("training_catalog", "training_catalog", ("code", "title", "valid_from", "valid_to"), {"code": kod, "title": f"SENTETİK eğitim {n:02d}", "valid_from": GUN}, kod, "code")
        ek(
            "rotation_record", "rotation_record",
            ("employee_id", "from_position_id", "to_position_id", "rotated_on", "valid_from", "valid_to"),
            {"employee_id": calisan[n - 1], "from_position_id": pozisyon[n - 1], "to_position_id": pozisyon[n % ADET], "rotated_on": "2026-03-01", "valid_from": GUN},
            calisan[n - 1], "employee_id",
        )
        ek("payroll_reference", "payroll_reference", ("employee_id", "period_code", "reference_code", "valid_from", "valid_to"), {"employee_id": calisan[n - 1], "period_code": "SENTETIK-202601", "reference_code": f"SENTETIK-BRD-{n:02d}", "valid_from": GUN}, f"SENTETIK-BRD-{n:02d}", "reference_code")
    kok_rapor = None
    for n in range(1, ADET + 1):
        kayit = ek("reporting_node", "reporting_node", ("org_unit_id", "parent_id", "title", "valid_from", "valid_to"), {"org_unit_id": org, "parent_id": kok_rapor, "title": f"SENTETİK rapor düğümü {n:02d}", "valid_from": GUN}, f"SENTETİK rapor düğümü {n:02d}", "title")
        if kok_rapor is None:
            kok_rapor = kayit
    urun = []
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-MAL-{n:02d}"
        urun.append(ek("product", "product", ("code", "title", "valid_from", "valid_to", "scope_firma", "scope_sektor"), {"code": kod, "title": f"SENTETİK malzeme {n:02d}", "valid_from": GUN, "scope_firma": ["702"], "scope_sektor": ["04"]}, kod, "code"))
    for n in range(1, ADET + 1):
        baslik = f"SENTETİK ürün ağacı {n:02d}"
        bas = ek("bom_header", "bom_header", ("product_code", "version_no", "title", "valid_from", "valid_to"), {"product_code": urun and "SENTETIK-MAL-01", "version_no": n, "title": baslik, "valid_from": GUN}, baslik, "title")
        ek("bom_line", "bom_line", ("header_id", "component_code", "quantity", "valid_from", "valid_to"), {"header_id": bas, "component_code": "SENTETIK-MAL-02", "quantity": "1.0000", "valid_from": GUN}, bas, "header_id")
        kod = f"SENTETIK-ROTA-{n:02d}"
        rota = ek("routing_header", "routing_header", ("code", "version_no", "title", "valid_from", "valid_to"), {"code": kod, "version_no": 1, "title": f"SENTETİK rota {n:02d}", "valid_from": GUN}, kod, "code")
        ek("routing_operation", "routing_operation", ("header_id", "seq", "name", "valid_from", "valid_to"), {"header_id": rota, "seq": 1, "name": f"SENTETİK rota adımı {n:02d}", "valid_from": GUN}, rota, "header_id")
        ek("product_lifecycle", "product_lifecycle", ("product_code", "valid_from", "valid_to"), {"product_code": f"SENTETIK-MAL-{n:02d}", "valid_from": GUN}, f"SENTETIK-MAL-{n:02d}", "product_code")
        ek("fixed_asset", "fixed_asset", ("code", "title", "location_id", "org_unit_id", "valid_from", "valid_to"), {"code": f"SENTETIK-VAR-{n:02d}", "title": f"SENTETİK duran varlık {n:02d}", "location_id": lok, "org_unit_id": org, "valid_from": GUN}, f"SENTETIK-VAR-{n:02d}", "code")
    sozlesmeler = []
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-SOZ-{n:02d}"
        kayit, yeni = _sozlesme(session, kod, grup, taraf[n - 1])
        sozlesmeler.append(kayit)
        yazilan += int(yeni)
        ek("contract_template", "contract_template", ("code", "contract_type_code", "title", "version_no", "body_text", "body_sha256", "valid_from", "valid_to"), {"code": f"SENTETIK-SBL-{n:02d}", "contract_type_code": "SENTETIK", "title": f"SENTETİK şablon {n:02d}", "version_no": 1, "body_text": f"SENTETİK şablon metni {n:02d}", "valid_from": GUN}, f"SENTETIK-SBL-{n:02d}", "code")
        ek("contract_critical_date", "contract_critical_date", ("contract_id", "kind", "anchor_on", "notice_days", "deadline", "valid_from", "valid_to"), {"contract_id": kayit, "kind": ("YENILEME", "FESIH", "IHBAR")[n % 3], "anchor_on": "2026-06-01", "notice_days": 10, "valid_from": GUN}, kayit, "contract_id")
        ek("contract_obligation", "contract_obligation", ("contract_id", "kind", "title", "amount", "currency", "valid_from", "valid_to"), {"contract_id": kayit, "kind": ("SLA", "CEZAI_SART", "FIYAT")[n % 3], "title": f"SENTETİK yükümlülük {n:02d}", "amount": "1.00", "currency": "TRY", "valid_from": GUN}, f"SENTETİK yükümlülük {n:02d}", "title")
    for n in range(1, ADET + 1):
        ek("contract_collateral_link", "contract_collateral_link", ("contract_id", "instrument_id", "valid_from", "valid_to"), {"contract_id": sozlesmeler[n - 1], "instrument_id": teminat[n - 1], "valid_from": GUN}, sozlesmeler[n - 1], "contract_id")
        yetki = _temsil(session, f"SENTETIK-YTK-{n:02d}", grup, gercek[n - 1])
        ek("authority_document", "authority_document", ("authority_id", "kind", "reference_code", "issued_on", "valid_from", "valid_to"), {"authority_id": yetki, "kind": "IMZA_SIRKULERI" if n % 2 else "VEKALETNAME", "reference_code": f"SENTETIK-YBL-{n:02d}", "issued_on": GUN, "valid_from": GUN}, f"SENTETIK-YBL-{n:02d}", "reference_code")
        ek("license_permit", "license_permit", ("party_id", "org_unit_id", "location_id", "kind", "reference_code", "expires_on", "valid_from", "valid_to"), {"party_id": ortak, "org_unit_id": org, "location_id": lok, "kind": ("EPDK", "CEVRE", "ISLETME")[n % 3], "reference_code": f"SENTETIK-LIS-{n:02d}", "expires_on": "2027-06-01", "valid_from": GUN}, f"SENTETIK-LIS-{n:02d}", "reference_code")
        verbis = ek("kvkk_verbis", "kvkk_verbis", ("party_id", "registry_ref", "valid_from", "valid_to"), {"party_id": taraf[n - 1], "registry_ref": f"SENTETIK-VRB-{n:02d}", "valid_from": GUN}, f"SENTETIK-VRB-{n:02d}", "registry_ref")
        ek("kvkk_processor_agreement", "kvkk_processor_agreement", ("controller_party_id", "processor_party_id", "contract_id", "verbis_id", "valid_from", "valid_to"), {"controller_party_id": grup, "processor_party_id": taraf[n - 1], "contract_id": sozlesmeler[n - 1], "verbis_id": verbis, "valid_from": GUN}, verbis, "verbis_id")
        ek("legal_dispute", "legal_dispute", ("party_id", "contract_id", "kind", "reference_code", "opened_on", "valid_from", "valid_to"), {"party_id": taraf[n - 1], "contract_id": sozlesmeler[n - 1], "kind": ("DAVA", "ICRA", "UYUSMAZLIK")[n % 3], "reference_code": f"SENTETIK-DAV-{n:02d}", "opened_on": GUN, "valid_from": GUN}, f"SENTETIK-DAV-{n:02d}", "reference_code")
        ek("intellectual_property", "intellectual_property", ("party_id", "kind", "title", "registry_ref", "valid_from", "valid_to"), {"party_id": ortak, "kind": "MARKA" if n % 2 else "FIKRI", "title": f"SENTETİK fikri kayıt {n:02d}", "registry_ref": f"SENTETIK-FKR-{n:02d}", "valid_from": GUN}, f"SENTETIK-FKR-{n:02d}", "registry_ref")
    for n in range(1, ADET + 1):
        kod = f"SENTETIK-TUR-{n:02d}"
        var = session.execute(text("SELECT code FROM contract_type WHERE code = :k"), {"k": kod}).scalar()
        if not var:
            session.execute(
                text(
                    """
                    INSERT INTO contract_type (code, name_tr, name_en, party_roles, party_roles_text, legal_basis, catalog_version, source_sha256)
                    VALUES (:code, :ad, :en, '[]'::jsonb, :rol, :dayanak, 'SENTETIK', :ozet)
                    """
                ),
                {
                    "code": kod,
                    "ad": f"SENTETİK bayilik türü {n:02d}",
                    "en": f"SYNTHETIC dealership {n:02d}",
                    "rol": "SENTETİK",
                    "dayanak": "SENTETİK katalog dışı tür. Resmi taksonomi değildir.",
                    "ozet": hashlib.sha256(kod.encode("ascii")).hexdigest(),
                },
            )
            yazilan += 1
            _isaret(session, "contract_type", kod)
        else:
            _isaret(session, "contract_type", kod)
    return {"yazilan": yazilan, "plan": planla()}


def _bayrak(tablo: str, sutun: str = "id") -> str:
    return f"{sutun} IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = '{tablo}')"


_SIL = (
    f"DELETE FROM payroll_reference WHERE {_bayrak('payroll_reference')}",
    f"DELETE FROM rotation_record WHERE {_bayrak('rotation_record')}",
    f"DELETE FROM training_record WHERE {_bayrak('training_record')}",
    f"DELETE FROM hr_employee WHERE {_bayrak('hr_employee')}",
    f"DELETE FROM bom_line WHERE {_bayrak('bom_line')}",
    f"DELETE FROM routing_operation WHERE {_bayrak('routing_operation')}",
    f"DELETE FROM contract_collateral_link WHERE {_bayrak('contract_collateral_link')}",
    f"DELETE FROM contract_obligation WHERE {_bayrak('contract_obligation')}",
    f"DELETE FROM contract_critical_date WHERE {_bayrak('contract_critical_date')}",
    f"DELETE FROM authority_document WHERE {_bayrak('authority_document')}",
    "DELETE FROM representation_member WHERE authority_id IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'representation_authority')",
    f"DELETE FROM representation_authority WHERE {_bayrak('representation_authority')}",
    f"DELETE FROM license_permit WHERE {_bayrak('license_permit')}",
    f"DELETE FROM kvkk_processor_agreement WHERE {_bayrak('kvkk_processor_agreement')}",
    f"DELETE FROM kvkk_verbis WHERE {_bayrak('kvkk_verbis')}",
    f"DELETE FROM legal_dispute WHERE {_bayrak('legal_dispute')}",
    f"DELETE FROM intellectual_property WHERE {_bayrak('intellectual_property')}",
    f"DELETE FROM finance_instrument WHERE {_bayrak('finance_instrument')}",
    f"DELETE FROM collection_channel WHERE {_bayrak('collection_channel')}",
    f"DELETE FROM cash_position WHERE {_bayrak('cash_position')}",
    f"DELETE FROM cost_snapshot WHERE {_bayrak('cost_snapshot')}",
    f"DELETE FROM price_node WHERE parent_id IS NOT NULL AND {_bayrak('price_node')}",
    f"DELETE FROM price_node WHERE {_bayrak('price_node')}",
    f"DELETE FROM quality_standard WHERE {_bayrak('quality_standard')}",
    f"DELETE FROM logistics_service WHERE {_bayrak('logistics_service')}",
    f"DELETE FROM customs_file WHERE {_bayrak('customs_file')}",
    f"DELETE FROM shared_service WHERE {_bayrak('shared_service')}",
    f"DELETE FROM brand WHERE {_bayrak('brand')}",
    f"DELETE FROM bank_master WHERE {_bayrak('bank_master')}",
    f"DELETE FROM fixed_asset WHERE {_bayrak('fixed_asset')}",
    f"DELETE FROM product_lifecycle WHERE {_bayrak('product_lifecycle')}",
    f"DELETE FROM routing_header WHERE {_bayrak('routing_header')}",
    f"DELETE FROM bom_header WHERE {_bayrak('bom_header')}",
    f"DELETE FROM hr_position WHERE {_bayrak('hr_position')}",
    f"DELETE FROM training_catalog WHERE {_bayrak('training_catalog')}",
    f"DELETE FROM reporting_node WHERE parent_id IS NOT NULL AND {_bayrak('reporting_node')}",
    f"DELETE FROM reporting_node WHERE {_bayrak('reporting_node')}",
    f"DELETE FROM contract_template WHERE {_bayrak('contract_template')}",
    f"DELETE FROM contract_card WHERE {_bayrak('contract_card')}",
    f"DELETE FROM location WHERE {_bayrak('location')}",
    f"DELETE FROM product WHERE {_bayrak('product')}",
    f"DELETE FROM org_unit WHERE {_bayrak('org_unit')}",
    "DELETE FROM altin_yasam_iz WHERE public.mdorm_sentetik_kimlik('altin_yasam_iz', to_jsonb(altin_yasam_iz)) IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'altin_yasam_iz')",
    "DELETE FROM altin_yasam WHERE public.mdorm_sentetik_kimlik('altin_yasam', to_jsonb(altin_yasam)) IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'altin_yasam')",
    "DELETE FROM party_role WHERE public.mdorm_sentetik_kimlik('party_role', to_jsonb(party_role)) IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'party_role')",
    "DELETE FROM party_identifier WHERE public.mdorm_sentetik_kimlik('party_identifier', to_jsonb(party_identifier)) IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'party_identifier')",
    "DELETE FROM party_company_link WHERE public.mdorm_sentetik_kimlik('party_company_link', to_jsonb(party_company_link)) IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'party_company_link')",
    f"DELETE FROM party WHERE {_bayrak('party')}",
    f"DELETE FROM contract_type WHERE {_bayrak('contract_type', 'code')}",
    f"DELETE FROM grup_sirket WHERE {_bayrak('grup_sirket')}",
    "DELETE FROM configurable_value WHERE list_code = 'SOZLESME_TURU' AND value_code IN (SELECT kimlik FROM sentetik_kayit WHERE tablo = 'configurable_value')",
)


def temizle(session: Session, *, onayla: bool) -> dict:
    from sqlalchemy.exc import DBAPIError

    if prod_mu():
        raise MdormError("PROD", "PROD ortamında sentetik temizleme kapalıdır.", 403)
    if onayla:
        session.execute(text("SELECT set_config('mdorm.sentetik_temizle', 'on', true)"))
    sayilar = []
    atlanan = []
    for komut in _SIL:
        where = komut.split(" WHERE ", 1)[1]
        tablo = komut.split(" ", 3)[2]
        adet = session.execute(text(f"SELECT count(*) FROM {tablo} WHERE {where}")).scalar()
        if onayla and adet:
            session.execute(text("SAVEPOINT sentetik_sil"))
            try:
                session.execute(text(komut))
                session.execute(text("RELEASE SAVEPOINT sentetik_sil"))
            except DBAPIError as exc:
                session.execute(text("ROLLBACK TO SAVEPOINT sentetik_sil"))
                kod = getattr(getattr(exc, "orig", None), "sqlstate", None) or "hata"
                atlanan.append({"tablo": tablo, "kod": str(kod)})
                adet = session.execute(text(f"SELECT count(*) FROM {tablo} WHERE {where}")).scalar()
        sayilar.append({"tablo": tablo, "adet": int(adet or 0)})
    if onayla:
        dogum_kolon = session.execute(
            text(
                """
                SELECT 1 FROM information_schema.columns
                 WHERE table_schema = 'public'
                   AND table_name = 'sentetik_kayit'
                   AND column_name = 'dogum_satir'
                """
            )
        ).scalar()
        for tablo in dict.fromkeys(komut.split(" ", 3)[2] for komut in _SIL):
            if any(item["tablo"] == tablo for item in atlanan):
                continue
            session.execute(text("SAVEPOINT sentetik_iz"))
            try:
                if dogum_kolon:
                    session.execute(
                        text(
                            f"""
                            DELETE FROM sentetik_dogum d
                             WHERE d.tablo = :t
                               AND d.kimlik IN (
                                 SELECT k.kimlik FROM sentetik_kayit k
                                  WHERE k.tablo = :t
                                    AND k.dogum_satir IS NOT NULL
                                    AND EXISTS (
                                      SELECT 1 FROM {tablo} x
                                       WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                                         AND (to_jsonb(x)->>'mdorm_dogum') IS DISTINCT FROM k.dogum_satir
                                    )
                               )
                            """
                        ),
                        {"t": tablo},
                    )
                    bayat = session.execute(
                        text(
                            f"""
                            DELETE FROM sentetik_kayit k
                             WHERE k.tablo = :t
                               AND k.dogum_satir IS NOT NULL
                               AND EXISTS (
                                 SELECT 1 FROM {tablo} x
                                  WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                                    AND (to_jsonb(x)->>'mdorm_dogum') IS DISTINCT FROM k.dogum_satir
                               )
                            """
                        ),
                        {"t": tablo},
                    ).rowcount
                    if int(bayat or 0):
                        atlanan.append({"tablo": tablo, "kod": "bayat"})
                kaldi = session.execute(
                    text(
                        f"""
                        SELECT count(*) FROM sentetik_kayit k
                         WHERE k.tablo = :t
                           AND EXISTS (
                             SELECT 1 FROM {tablo} x
                              WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                           )
                        """
                    ),
                    {"t": tablo},
                ).scalar()
                session.execute(
                    text(
                        f"""
                        DELETE FROM entity_version
                         WHERE entity_type = :t
                           AND entity_id IN (
                             SELECT k.kimlik FROM sentetik_kayit k
                              WHERE k.tablo = :t
                                AND NOT EXISTS (
                                  SELECT 1 FROM {tablo} x
                                   WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                                )
                           )
                        """
                    ),
                    {"t": tablo},
                )
                session.execute(
                    text(
                        f"""
                        DELETE FROM sentetik_dogum d
                         WHERE d.tablo = :t
                           AND d.kimlik IN (
                             SELECT k.kimlik FROM sentetik_kayit k
                              WHERE k.tablo = :t
                                AND NOT EXISTS (
                                  SELECT 1 FROM {tablo} x
                                   WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                                )
                           )
                        """
                    ),
                    {"t": tablo},
                )
                session.execute(
                    text(
                        f"""
                        DELETE FROM sentetik_kayit k
                         WHERE k.tablo = :t
                           AND NOT EXISTS (
                             SELECT 1 FROM {tablo} x
                              WHERE public.mdorm_sentetik_kimlik(:t, to_jsonb(x)) = k.kimlik
                           )
                        """
                    ),
                    {"t": tablo},
                )
                if int(kaldi or 0):
                    atlanan.append({"tablo": tablo, "kod": "42501"})
                session.execute(text("RELEASE SAVEPOINT sentetik_iz"))
            except DBAPIError as exc:
                session.execute(text("ROLLBACK TO SAVEPOINT sentetik_iz"))
                kod = getattr(getattr(exc, "orig", None), "sqlstate", None) or "hata"
                atlanan.append({"tablo": tablo, "kod": str(kod)})
    return {"onayla": onayla, "satirlar": sayilar, "atlanan": atlanan}
