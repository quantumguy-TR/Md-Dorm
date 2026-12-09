"""Ana veri öznitelik modeli ve 41/41a katalog. Kaynak dışı satır üretilmez."""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.scope import can_see, principal_pairs, require_write_pair

_KAYNAK = Path(__file__).resolve().parent / "data" / "katalog_0197.json"
_KCI = re.compile(r"^(KCI-[A-Z]+)-(.+)$")
_TARIH = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIPLER = frozenset({"metin", "tam_sayi", "tarih", "mantiksal"})
_KOD = ("prm", "vkn", "tckn")
_KOK = ("esik", "esig", "odeme", "pozisyon", "matris", "limit", "prm", "vkn", "tckn")
_SADE = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ç": "c", "ö": "o", "ü": "u"})
_CONFUSABLE = str.maketrans({
    "А": "A", "а": "a", "Α": "A", "α": "a",
    "В": "B", "в": "b", "Β": "B", "β": "b",
    "Е": "E", "е": "e", "Ε": "E", "ε": "e",
    "К": "K", "к": "k", "Κ": "K", "κ": "k",
    "М": "M", "м": "m", "Μ": "M",
    "Н": "H", "н": "h", "Η": "H",
    "О": "O", "о": "o", "Ο": "O", "ο": "o",
    "Р": "P", "р": "p", "Ρ": "P", "ρ": "p",
    "С": "C", "с": "c",
    "Т": "T", "т": "t", "Τ": "T", "τ": "t",
    "У": "Y", "у": "y", "Υ": "Y",
    "Х": "X", "х": "x", "Χ": "X", "χ": "x",
    "І": "I", "і": "i", "Ι": "I", "ι": "i",
})
_AD_AZAMI = 200
_TAM_SAYI_SINIR = 2_147_483_647
_VARLIK = {
    "party": "party",
    "product": "product",
    "org_unit": "org_unit",
    "location": "location",
    "representation_authority": "representation_authority",
}


def kaynak() -> dict:
    return json.loads(_KAYNAK.read_text(encoding="utf-8"))


def kci_ac(metin: str) -> list[tuple[str, str]]:
    """Belgedeki KCI hücresini kimliklere ayırır. Aralık ve eğik çizgi belgedeki işarettir."""
    bulundu: list[tuple[str, str]] = []
    for parca in str(metin or "").split(","):
        parca = parca.strip()
        if not parca or parca.startswith("Tüm"):
            continue
        notu = ""
        if "(" in parca:
            kod_kismi, _, rest = parca.partition("(")
            parca = kod_kismi.strip()
            notu = rest.rstrip(")").strip()
        eslesen = _KCI.match(parca.replace(" ", ""))
        if not eslesen:
            continue
        on, sayilar = eslesen.group(1), eslesen.group(2)
        if "…" in sayilar or "..." in sayilar:
            sol, sag = re.split(r"…|\.\.\.", sayilar)
            nolar = range(int(sol), int(sag) + 1)
        elif "/" in sayilar:
            nolar = [int(parca_no) for parca_no in sayilar.split("/")]
        else:
            nolar = [int(sayilar)]
        for no in nolar:
            bulundu.append((f"{on}-{no}", notu))
    return bulundu


def kci_kimlikleri(govde: dict | None = None) -> list[dict]:
    govde = govde or kaynak()
    kimlik: dict[str, list[str]] = {}
    for ham in govde["kci_ham"]:
        for kod, notu in kci_ac(ham):
            kimlik.setdefault(kod, [])
            if notu and notu not in kimlik[kod]:
                kimlik[kod].append(notu)
    return [{"kod": kod, "belge_notu": " · ".join(notlar)} for kod, notlar in sorted(kimlik.items())]


def bosluklar(govde: dict | None = None) -> list[dict]:
    govde = govde or kaynak()
    oge = sum(len(alan["ogeler"]) for alan in govde["alanlar"])
    bulunan = len(kci_kimlikleri(govde))
    beklenen = int(govde["kci_beklenen"])
    return [
        {
            "konu": "kci_kimlik",
            "bulunan": bulunan,
            "beklenen": beklenen,
            "eksik": beklenen - bulunan,
            "not_metin": "Belge 74 KCI der. Yazılmayan kimliklerin kodu belgede yok. Uydurulmadı.",
        },
        {
            "konu": "oznitelik_tip",
            "bulunan": 0,
            "beklenen": oge,
            "eksik": oge,
            "not_metin": "İçe aktarılan özniteliklerin tipi belgede yok.",
        },
        {
            "konu": "oznitelik_zorunluluk",
            "bulunan": 0,
            "beklenen": oge,
            "eksik": oge,
            "not_metin": "İçe aktarılan özniteliklerin zorunluluğu belgede yok.",
        },
        {
            "konu": "oznitelik_dogrulama",
            "bulunan": 0,
            "beklenen": oge,
            "eksik": oge,
            "not_metin": "İçe aktarılan özniteliklerin doğrulaması belgede yok.",
        },
        {
            "konu": "parametre_degeri",
            "bulunan": 0,
            "beklenen": None,
            "eksik": 0,
            "not_metin": "PRM değeri belgede yok. Eklenmedi.",
        },
        {
            "konu": "esik",
            "bulunan": 0,
            "beklenen": None,
            "eksik": 0,
            "not_metin": "Eşik değeri parametre olarak eklenmedi. Parantez notu kimlik değildir.",
        },
        {
            "konu": "vkn",
            "bulunan": 0,
            "beklenen": None,
            "eksik": 0,
            "not_metin": "VKN listesi belgede yok. Eklenmedi.",
        },
        {
            "konu": "pozisyon_kodu",
            "bulunan": 0,
            "beklenen": None,
            "eksik": 0,
            "not_metin": "Pozisyon kodu belgede yok. Eklenmedi.",
        },
        {
            "konu": "odeme_matrisi",
            "bulunan": 0,
            "beklenen": None,
            "eksik": 0,
            "not_metin": "Ödeme matrisi belgede yok. Eklenmedi.",
        },
    ]


def yukle(connection) -> None:
    """Göç içe aktarımı. Tablolar boşsa yazar. Mevcut ana veri tablosuna dokunmaz."""
    if int(connection.execute(text("SELECT count(*) FROM alan_karti")).scalar() or 0):
        return
    govde = kaynak()
    for alan in govde["alanlar"]:
        alan_ad = _norm_ad(alan["ad"])
        connection.execute(
            text(
                """
                INSERT INTO alan_karti (id, sira, ad, kod_durumu, kaynak)
                VALUES (:id, :sira, :ad, 'belgede yok', :kaynak)
                """
            ),
            {
                "id": f"av2-{alan['sira']:02d}",
                "sira": alan["sira"],
                "ad": alan_ad,
                "kaynak": govde["kaynak"]["ana_veri"],
            },
        )
        for sira, oge in enumerate(alan["ogeler"], 1):
            connection.execute(
                text(
                    """
                    INSERT INTO oznitelik_tanimi (
                      id, alan_karti_id, sira, ad, tip, zorunluluk, dogrulama, kaynak, durum, surum,
                      talep_eden, talep_pozisyon, created_at
                    ) VALUES (
                      :id, :alan, :sira, :ad, 'belgede yok', 'belgede yok', 'belgede yok', 'belge',
                      'YAYIN', 1, 'belge', 'belge', CURRENT_TIMESTAMP
                    )
                    """
                ),
                {
                    "id": f"av2-{alan['sira']:02d}-{sira:02d}",
                    "alan": f"av2-{alan['sira']:02d}",
                    "sira": sira,
                    "ad": _norm_ad(oge),
                },
            )
    for kural in govde["kurallar"]:
        connection.execute(
            text(
                """
                INSERT INTO kural_ailesi (kod, ad, kaynak, mekanizma, surecler, ornek_kci, sistem_sonucu, nerede)
                VALUES (:kod, :ad, :kaynak, :mekanizma, :surecler, :ornek_kci, :sistem_sonucu, :nerede)
                """
            ),
            kural,
        )
    for olay in govde["olaylar"]:
        connection.execute(
            text(
                """
                INSERT INTO olay_katalogu (kod, ad, yayinci, aboneler, ana_veri_anahtari, tetiklenen_kural)
                VALUES (:kod, :ad, :yayinci, :aboneler, :ana_veri_anahtari, :tetiklenen_kural)
                """
            ),
            olay,
        )
    for kimlik in kci_kimlikleri(govde):
        connection.execute(
            text("INSERT INTO kci_kimlik (kod, belge_notu) VALUES (:kod, :belge_notu)"),
            kimlik,
        )
    for bosluk in bosluklar(govde):
        connection.execute(
            text(
                """
                INSERT INTO katalog_bosluk (konu, bulunan, beklenen, eksik, not_metin)
                VALUES (:konu, :bulunan, :beklenen, :eksik, :not_metin)
                """
            ),
            bosluk,
        )


def _norm_ad(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    return " ".join(text.replace("\r", " ").replace("\n", " ").split())


def _govde(value: str) -> str:
    """NFKC, biçim ve sıfır genişlik silinir, benzer harf Latin'e iner, Türkçe sadeleşir."""
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) not in {"Cf", "Cc"})
    text = text.translate(_CONFUSABLE)
    text = text.casefold()
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    return text.translate(_SADE)


def _kelimeler(value: str) -> list[str]:
    kelime: list[str] = []
    buf: list[str] = []
    for ch in _govde(value):
        if ch.isascii() and ch.isalnum():
            buf.append(ch)
        elif buf:
            kelime.append("".join(buf))
            buf = []
    if buf:
        kelime.append("".join(buf))
    return kelime


def ad_norm(value: str) -> str:
    return " ".join(_govde(_norm_ad(value)).split())


def _yasak_anahtar(value: str) -> bool:
    govde = _govde(value)
    iskelet = "".join(ch for ch in govde if ch.isascii() and ch.isalnum())
    if any(kod in iskelet for kod in _KOD):
        return True
    return any(kelime.startswith(kok) for kelime in _kelimeler(value) for kok in _KOK)


def _nul_var(*values) -> bool:
    return any("\x00" in str(value) for value in values if value is not None)


def _yeni() -> str:
    from ulid import ULID

    return str(ULID())


def _say(session: Session, tablo: str) -> int:
    sorgu = {
        "alan_karti": "SELECT count(*) FROM alan_karti",
        "oznitelik_tanimi": "SELECT count(*) FROM oznitelik_tanimi",
        "kural_ailesi": "SELECT count(*) FROM kural_ailesi",
        "olay_katalogu": "SELECT count(*) FROM olay_katalogu",
        "kci_kimlik": "SELECT count(*) FROM kci_kimlik",
    }[tablo]
    return int(session.execute(text(sorgu)).scalar() or 0)


def ozet(session: Session) -> dict:
    bos = [dict(row) for row in session.execute(text("SELECT konu, bulunan, beklenen, eksik, not_metin FROM katalog_bosluk ORDER BY konu")).mappings()]
    return {
        "alan": _say(session, "alan_karti"),
        "oznitelik": _say(session, "oznitelik_tanimi"),
        "kural": _say(session, "kural_ailesi"),
        "olay": _say(session, "olay_katalogu"),
        "kci": _say(session, "kci_kimlik"),
        "bosluk": bos,
        "kaynak": kaynak()["kaynak"],
    }


def liste_alan(session: Session) -> list[dict]:
    rows = session.execute(text("SELECT id, sira, ad, kod_durumu, kaynak FROM alan_karti ORDER BY sira")).mappings()
    return [dict(row) for row in rows]


def liste_oznitelik(session: Session, alan_ad: str | None = None) -> list[dict]:
    if alan_ad is not None and _nul_var(alan_ad):
        raise MdormError("BICIM", "Alan adı boş karakter içeremez.", 422)
    if alan_ad:
        alan_ad = _norm_ad(alan_ad)
    sql = """
        SELECT o.id, a.ad AS alan_ad, o.sira, o.ad, o.tip, o.zorunluluk, o.dogrulama,
               o.kaynak, o.durum, o.surum
        FROM oznitelik_tanimi o
        JOIN alan_karti a ON a.id = o.alan_karti_id
    """
    params: dict = {}
    if alan_ad:
        sql += " WHERE a.ad = :alan"
        params["alan"] = alan_ad
    sql += " ORDER BY a.sira, o.surum, o.sira NULLS LAST, o.ad"
    return [dict(row) for row in session.execute(text(sql), params).mappings()]


def liste_kural(session: Session) -> list[dict]:
    rows = session.execute(text("SELECT kod, ad, kaynak, surecler, sistem_sonucu, ornek_kci FROM kural_ailesi ORDER BY length(kod), kod")).mappings()
    return [dict(row) for row in rows]


def liste_olay(session: Session) -> list[dict]:
    rows = session.execute(
        text("SELECT kod, ad, yayinci, aboneler, ana_veri_anahtari, tetiklenen_kural FROM olay_katalogu ORDER BY kod")
    ).mappings()
    return [dict(row) for row in rows]


def liste_kci(session: Session) -> list[dict]:
    rows = session.execute(text("SELECT kod, belge_notu FROM kci_kimlik ORDER BY kod")).mappings()
    return [dict(row) for row in rows]


def oznitelik_talebi(session: Session, principal, body: dict, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Öznitelik talebini veri sorumlusu açar.", 403)
    if any(_yasak_anahtar(anahtar) for anahtar in body):
        raise MdormError("PARAMETRE", "PRM, eşik, VKN, pozisyon ve ödeme matrisi eklenmez.", 422)
    if not isinstance(body.get("ad"), str) or not isinstance(body.get("alan_ad"), str):
        raise MdormError("BICIM", "Öznitelik adı metin olmalıdır.", 422)
    alan_ad = _norm_ad(body["alan_ad"])
    ad = _norm_ad(body["ad"])
    tip = body.get("tip")
    if not isinstance(tip, str):
        raise MdormError("BICIM", "Tip metin olmalıdır.", 422)
    if _nul_var(alan_ad, ad, tip, body.get("dogrulama")):
        raise MdormError("BICIM", "Boş karakter kabul edilmez.", 422)
    if _yasak_anahtar(ad):
        raise MdormError("PARAMETRE", "PRM, eşik, VKN, pozisyon ve ödeme matrisi eklenmez.", 422)
    if tip not in _TIPLER or len(ad) > _AD_AZAMI or len(alan_ad) > _AD_AZAMI:
        raise MdormError("BICIM", "Tip metin, tam_sayi, tarih veya mantiksal olmalıdır. Ad en çok 200 karakterdir.", 422)
    if not isinstance(body.get("zorunlu"), bool):
        raise MdormError("BICIM", "Zorunluluk doğru ya da yanlış olmalıdır.", 422)
    dogrulama = str(body.get("dogrulama") or "")
    if dogrulama not in {"", "bos_olamaz"}:
        raise MdormError("PARAMETRE", "Doğrulama boş ya da bos_olamaz olabilir. Eşik eklenmez.", 422)
    if not ad:
        raise MdormError("BICIM", "Öznitelik adı boş olamaz.", 422)
    alan = session.execute(
        text(
            """
            SELECT id FROM alan_karti
            WHERE btrim(regexp_replace(replace(replace(ad, E'\\r', ' '), E'\\n', ' '), '[[:space:]]+', ' ', 'g')) = :ad
            """
        ),
        {"ad": alan_ad},
    ).one_or_none()
    if alan is None:
        raise MdormError("ALAN_YOK", "Alan kartı belgedeki adla bulunamadı.", 404)
    surum = int(
        session.execute(
            text(
                """
                SELECT coalesce(max(surum), 0) FROM oznitelik_tanimi
                WHERE alan_karti_id = :alan
                  AND ad_norm = btrim(regexp_replace(lower(:ad), '[[:space:]]+', ' ', 'g'))
                """
            ),
            {"alan": alan.id, "ad": ad},
        ).scalar()
        or 0
    ) + 1
    kimlik = _yeni()
    gorev = _yeni()
    try:
        session.execute(
        text(
            """
            INSERT INTO oznitelik_tanimi (
              id, alan_karti_id, sira, ad, tip, zorunluluk, dogrulama, kaynak, durum, surum,
              talep_eden, talep_pozisyon, created_at
            ) VALUES (
              :id, :alan, NULL, :ad, :tip, :zorunluluk, :dogrulama, 'talep', 'ONAY_BEKLIYOR', :surum,
              :eden, :pozisyon, :now
            )
            """
        ),
        {
            "id": kimlik,
            "alan": alan.id,
            "ad": ad,
            "tip": tip,
            "zorunluluk": "zorunlu" if body["zorunlu"] else "istege_bagli",
            "dogrulama": dogrulama or "yok",
            "surum": surum,
            "eden": principal.sub,
            "pozisyon": principal.position_code,
            "now": now,
        },
        )
        session.flush()
    except IntegrityError as exc:
        raise MdormError("MUKERRER", "Aynı öznitelik adı bu alanda onay bekliyor.", 409) from exc
    session.execute(
        text(
            """
            INSERT INTO approval_task (id, subject_type, subject_id, required_role, status, created_at, stage, chain_role, requested_by)
            VALUES (:id, 'oznitelik', :subject, 'ANA_VERI_BIRIMI', 'BEKLIYOR', :now, 1, 'ANA_VERI_BIRIMI', :actor)
            """
        ),
        {"id": gorev, "subject": kimlik, "now": now, "actor": principal.sub},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="OZNITELIK_TALEP",
        object_ref=f"oznitelik_tanimi:{kimlik}",
        detail={"alan_ad": alan_ad, "ad": ad, "surum": surum, "gorev": gorev},
    )
    return {"id": kimlik, "durum": "ONAY_BEKLIYOR", "surum": surum, "gorev": gorev, "alan_ad": alan_ad, "ad": ad}


def oznitelik_yayin(session: Session, principal, oznitelik_id: str, now: datetime) -> dict:
    if not isinstance(oznitelik_id, str) or _nul_var(oznitelik_id):
        raise MdormError("BICIM", "Öznitelik kimliği boş karakter içeremez.", 422)
    oznitelik_id = oznitelik_id.strip()
    if not principal.has("ANA_VERI_BIRIMI"):
        raise MdormError("YETKI", "Özniteliği ana veri birimi yayınlar.", 403)
    row = session.execute(
        text("SELECT id, durum, talep_eden, surum, ad FROM oznitelik_tanimi WHERE id = :id"),
        {"id": oznitelik_id},
    ).one_or_none()
    if row is None:
        raise MdormError("YOK", "Öznitelik talebi yok.", 404)
    if row.durum != "ONAY_BEKLIYOR":
        raise MdormError("DURUM", "Yalnız onay bekleyen öznitelik yayınlanır.", 409)
    if row.talep_eden == principal.sub:
        raise MdormError("DORT_GOZ", "Talebi açan aynı özniteliği yayınlayamaz.", 403)
    gorev = session.execute(
        text(
            """
            SELECT id FROM approval_task
            WHERE subject_type = 'oznitelik' AND subject_id = :id AND status = 'BEKLIYOR'
            """
        ),
        {"id": oznitelik_id},
    ).one_or_none()
    if gorev is None:
        raise MdormError("DORT_GOZ", "Yayın görevi yok.", 409)
    _onay_kaydi(session, oznitelik_id, principal, now)
    session.execute(
        text(
            """
            UPDATE approval_task
            SET status = 'ONAYLANDI', decision = 'ONAY', decided_by = :actor, decided_by_position = :pozisyon, decided_at = :now
            WHERE id = :id
            """
        ),
        {"actor": principal.sub, "pozisyon": principal.position_code, "now": now, "id": gorev.id},
    )
    try:
        session.execute(
            text("UPDATE oznitelik_tanimi SET durum = 'YAYIN', yayinlayan = :actor WHERE id = :id"),
            {"actor": principal.sub, "id": oznitelik_id},
        )
        session.flush()
    except IntegrityError as exc:
        raise MdormError("TEKILLIK", "Aynı ad ve sürüm zaten kayıtlı.", 409) from exc
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="OZNITELIK_YAYIN",
        object_ref=f"oznitelik_tanimi:{oznitelik_id}",
        detail={"surum": row.surum, "ad": row.ad},
    )
    return {"id": oznitelik_id, "durum": "YAYIN", "surum": row.surum, "gorev_durumu": "ONAYLANDI"}


def oznitelik_karar(session: Session, principal, task, decision: str, reason: str, now: datetime) -> dict:
    """Genel karar ucu. ONAY yayınlar. IADE görevi REDDEDILDI yapar ve adı yeniden açar."""
    row = session.execute(
        text("SELECT id, durum, talep_eden, surum, ad FROM oznitelik_tanimi WHERE id = :id"),
        {"id": task["subject_id"]},
    ).one_or_none()
    if row is None or row.durum != "ONAY_BEKLIYOR":
        raise MdormError("DURUM", "Yalnız onay bekleyen öznitelik karara bağlanır.", 409)
    if row.talep_eden == principal.sub or task.get("requested_by") == principal.sub:
        raise MdormError("DORT_GOZ", "Talebi açan aynı özniteliği onaylayamaz.", 403)
    if decision == "ONAY":
        _onay_kaydi(session, row.id, principal, now)
        session.execute(
            text(
                """
                UPDATE approval_task
                SET status = 'ONAYLANDI', decision = 'ONAY', reason = :reason, decided_by = :actor,
                    decided_by_position = :pozisyon, decided_at = :now
                WHERE id = :id
                """
            ),
            {"reason": reason, "actor": principal.sub, "pozisyon": principal.position_code, "now": now, "id": task["id"]},
        )
        try:
            session.execute(
                text("UPDATE oznitelik_tanimi SET durum = 'YAYIN', yayinlayan = :actor WHERE id = :id"),
                {"actor": principal.sub, "id": row.id},
            )
            session.flush()
        except IntegrityError as exc:
            raise MdormError("TEKILLIK", "Aynı ad ve sürüm zaten kayıtlı.", 409) from exc
        append_audit(
            session,
            at=now,
            actor=principal.sub,
            position=principal.position_code,
            action="OZNITELIK_YAYIN",
            object_ref=f"oznitelik_tanimi:{row.id}",
            detail={"surum": row.surum, "ad": row.ad, "gorev_durumu": "ONAYLANDI"},
        )
        return {"durum": "YAYIN", "id": row.id, "gorev_durumu": "ONAYLANDI"}
    session.execute(
        text(
            """
            UPDATE approval_task
            SET status = 'REDDEDILDI', decision = 'RED', reason = :reason, decided_by = :actor,
                decided_by_position = :pozisyon, decided_at = :now
            WHERE id = :id
            """
        ),
        {"reason": reason, "actor": principal.sub, "pozisyon": principal.position_code, "now": now, "id": task["id"]},
    )
    session.execute(
        text("UPDATE oznitelik_tanimi SET durum = 'REDDEDILDI' WHERE id = :id"),
        {"id": row.id},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="OZNITELIK_RED",
        object_ref=f"oznitelik_tanimi:{row.id}",
        detail={"surum": row.surum, "ad": row.ad, "gorev_durumu": "REDDEDILDI"},
    )
    return {"durum": "REDDEDILDI", "id": row.id, "gorev_durumu": "REDDEDILDI"}


def _varlik_bul(session: Session, tur: str, kimlik: str):
    tur = str(tur or "").strip()
    kimlik = str(kimlik or "").strip()
    if _nul_var(tur, kimlik):
        raise MdormError("BICIM", "Varlık türü veya kimliği boş karakter içeremez.", 422)
    tablo = _VARLIK.get(tur)
    if tablo is None:
        raise MdormError("BICIM", "Varlık türü katalogda yok.", 422)
    row = session.execute(
        text(f"SELECT scope_sektor, scope_firma FROM {tablo} WHERE id = :id"),
        {"id": kimlik},
    ).one_or_none()
    if row is None:
        raise MdormError("YOK", "Varlık yok.", 404)
    return tur, kimlik, row


def _varlik_gor(session: Session, principal, tur: str, kimlik: str) -> tuple[str, str]:
    tur, kimlik, row = _varlik_bul(session, tur, kimlik)
    if not principal_pairs(principal):
        raise MdormError("KAPSAM", "Boş kapsam yazamaz ve okuyamaz.", 403)
    if not can_see(principal, row.scope_sektor, row.scope_firma):
        raise MdormError("YOK", "Varlık yok.", 404)
    return tur, kimlik


def _onay_kaydi(session: Session, oznitelik_id: str, principal, now: datetime) -> None:
    from mdorm.altin_aday import _istek

    _istek(session, principal)
    session.execute(
        text("SELECT mdorm_oznitelik_karar_ekle(:id, :oznitelik, 'ONAY', :now)"),
        {"id": _yeni(), "oznitelik": oznitelik_id, "now": now},
    )


def _varlik_yaz(session: Session, principal, tur: str, kimlik: str) -> tuple[str, str]:
    """Yazma require_write_pair kullanır. Görünmeyen kayıt 404 döner, sızdırılmaz.

    Değer kapsam çiftine bölünmez. Görünen kayıtta her çift yazanın çiftlerinden
    biriyle eşleşmelidir. Çapraz çift 403 döner.
    """
    tur, kimlik, row = _varlik_bul(session, tur, kimlik)
    if not principal_pairs(principal) or not can_see(principal, row.scope_sektor, row.scope_firma):
        raise MdormError("YOK", "Varlık yok.", 404)
    require_write_pair(principal, row.scope_sektor, row.scope_firma)
    return tur, kimlik


def _deger_dogrula(row, deger) -> str:
    if row.tip == "belgede yok":
        raise MdormError("BELGEDE_YOK", "Bu özniteliğin tipi belgede yok. Değer yazılmaz.", 422)
    if isinstance(deger, str) and "\x00" in deger:
        raise MdormError("BICIM", "Değer boş karakter içeremez.", 422)
    if row.zorunluluk == "zorunlu" and deger in (None, ""):
        raise MdormError("BICIM", "Zorunlu öznitelik boş yazılmaz.", 422)
    if row.dogrulama == "bos_olamaz" and deger in (None, ""):
        raise MdormError("BICIM", "Doğrulama boş değeri reddetti.", 422)
    if row.tip == "tam_sayi":
        if isinstance(deger, bool) or not isinstance(deger, int) or not -_TAM_SAYI_SINIR <= deger <= _TAM_SAYI_SINIR:
            raise MdormError("BICIM", "Değer sınır içindeki tam sayı olmalıdır.", 422)
    elif row.tip == "mantiksal":
        if not isinstance(deger, bool):
            raise MdormError("BICIM", "Değer mantıksal olmalıdır.", 422)
    elif row.tip == "tarih":
        if not isinstance(deger, str) or not _TARIH.fullmatch(deger):
            raise MdormError("BICIM", "Değer YYYY-AA-GG tarihi olmalıdır.", 422)
        try:
            datetime.fromisoformat(deger)
        except ValueError as exc:
            raise MdormError("BICIM", "Değer gerçek tarih olmalıdır.", 422) from exc
    elif row.tip == "metin":
        if not isinstance(deger, str) or len(deger) > 500:
            raise MdormError("BICIM", "Değer en çok 500 karakterlik metin olmalıdır.", 422)
    else:
        raise MdormError("BICIM", "Tip tanınmıyor.", 422)
    return json.dumps(deger, ensure_ascii=False)


def deger_yaz(session: Session, principal, body: dict, now: datetime) -> dict:
    if not principal.has("VERI_SORUMLUSU"):
        raise MdormError("YETKI", "Öznitelik değerini veri sorumlusu yazar.", 403)
    if any(_yasak_anahtar(anahtar) for anahtar in body):
        raise MdormError("PARAMETRE", "PRM, eşik, VKN, pozisyon ve ödeme matrisi eklenmez.", 422)
    oznitelik_id = body.get("oznitelik_id")
    if not isinstance(oznitelik_id, str) or _nul_var(oznitelik_id):
        raise MdormError("BICIM", "Öznitelik kimliği metin olmalıdır.", 422)
    row = session.execute(
        text("SELECT id, durum, tip, zorunluluk, dogrulama FROM oznitelik_tanimi WHERE id = :id"),
        {"id": oznitelik_id.strip()},
    ).one_or_none()
    if row is None or row.durum != "YAYIN":
        raise MdormError("YAYIN_YOK", "Değer yalnız yayınlanmış özniteliğe yazılır.", 409)
    deger = body.get("deger")
    metin = _deger_dogrula(row, deger)
    varlik_turu, varlik_id = _varlik_yaz(session, principal, body.get("varlik_turu"), body.get("varlik_id"))
    once = session.execute(
        text(
            """
            SELECT deger_metin FROM oznitelik_deger
            WHERE oznitelik_id = :oznitelik AND varlik_turu = :tur AND varlik_id = :varlik
            ORDER BY kayit_zamani DESC LIMIT 1
            """
        ),
        {"oznitelik": row.id, "tur": varlik_turu, "varlik": varlik_id},
    ).scalar()
    kimlik = _yeni()
    session.execute(
        text(
            """
            INSERT INTO oznitelik_deger (id, oznitelik_id, varlik_turu, varlik_id, deger_metin, kaydeden, kayit_zamani)
            VALUES (:id, :oznitelik, :tur, :varlik, :deger, :eden, :now)
            """
        ),
        {"id": kimlik, "oznitelik": row.id, "tur": varlik_turu, "varlik": varlik_id, "deger": metin, "eden": principal.sub, "now": now},
    )
    append_audit(
        session,
        at=now,
        actor=principal.sub,
        position=principal.position_code,
        action="OZNITELIK_DEGER",
        object_ref=f"oznitelik_deger:{kimlik}",
        detail={"oznitelik_id": row.id, "varlik_turu": varlik_turu, "varlik_id": varlik_id, "eski": once, "yeni": metin},
    )
    return {"id": kimlik, "oznitelik_id": row.id, "varlik_turu": varlik_turu, "varlik_id": varlik_id, "deger": deger}


def deger_oku(session: Session, principal, varlik_turu: str, varlik_id: str) -> dict:
    varlik_turu, varlik_id = _varlik_gor(session, principal, varlik_turu, varlik_id)
    rows = session.execute(
        text(
            """
            SELECT DISTINCT ON (oznitelik_id) id, oznitelik_id, deger_metin, kayit_zamani
            FROM oznitelik_deger
            WHERE varlik_turu = :tur AND varlik_id = :varlik
            ORDER BY oznitelik_id, kayit_zamani DESC
            """
        ),
        {"tur": varlik_turu, "varlik": varlik_id},
    ).mappings()
    return {"varlik_turu": varlik_turu, "varlik_id": varlik_id, "degerler": [dict(row) for row in rows]}


