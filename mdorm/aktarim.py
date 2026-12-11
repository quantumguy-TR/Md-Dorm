"""Toplu aktarım. Kaynak sistemlerden gelen iş ortağı verisi ara tabloya olduğu gibi yazılır,
sorunlar işaretlenir, temizlik burada yapılır, temiz satır asıl kayda terfi eder.

11 Aralık 2026 kararı: gerçek veri maskelenmeden yüklenir. Kimlik değerleri denetim izine,
günlüğe ve komut çıktısına yazılmaz; yalnız sayılar ve satır numaraları yazılır."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime
from pathlib import Path

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title
from mdorm.validators import mersis_bicim_uygun, tckn_gecerli, vkn_gecerli

SORUNLAR = {
    "UNVAN_BOS": "Unvan ya da ad boş",
    "KIMLIK_YOK": "Vergi ya da kimlik numarası yok",
    "VKN_GECERSIZ": "Vergi numarası geçersiz",
    "TCKN_GECERSIZ": "Kimlik numarası geçersiz",
    "MERSIS_GECERSIZ": "MERSİS numarası biçimi uygun değil",
    "TUR_BELIRSIZ": "Tüzel mi gerçek kişi mi belli değil",
    "KAPSAM_YOK": "Firma ya da sektör kodu yok",
    "KAPSAM_TANIMSIZ": "Firma ya da sektör kodu tanımlı değil",
    "KIMLIK_COK_UNVAN": "Aynı numara farklı unvanlarla geçiyor",
    "UNVAN_COK_KIMLIK": "Aynı unvan farklı numaralarla geçiyor",
}
# Aynı numaranın aynı unvanla birden çok firmada geçmesi sorun değildir: terfide tek kayıt olur.

_BASLIK = {
    "kaynak_anahtar": ("kaynak_anahtar", "kart_kodu", "cari_kod", "code", "kod", "logo_kart"),
    "firma_no": ("firma_no", "firma", "sirket_no"),
    "sektor": ("sektor", "sektor_kodu"),
    "tur": ("tur", "kisi_turu", "party_type"),
    "unvan": ("unvan", "ad", "definition_", "title", "kisi_adi"),
    "vkn": ("vkn", "vergi_no", "taxnr", "vergi_numarasi"),
    "tckn": ("tckn", "tc_kimlik_no", "tckno", "kimlik_no"),
    "mersis": ("mersis", "mersis_no"),
}
_DUZELTILEBILIR = ("firma_no", "sektor", "tur", "unvan", "vkn", "tckn", "mersis")
_AZAMI_SATIR = 200_000


def _new_id() -> str:
    from ulid import ULID

    return str(ULID())


def _rakam(deger: str) -> str:
    return re.sub(r"[\s.\-/]", "", deger or "")


def _tur(deger: str) -> str:
    d = (deger or "").strip().upper().replace("İ", "I")
    if d in {"TUZEL", "T", "TUZEL KISI", "SIRKET"}:
        return "TUZEL"
    if d in {"GERCEK", "G", "GERCEK KISI", "SAHIS"}:
        return "GERCEK"
    return ""


def _coz(ham: dict) -> dict:
    kucuk = {str(k).strip().lower(): (v or "").strip() for k, v in ham.items() if k is not None}
    alan = {}
    kullanilan = set()
    for hedef, adlar in _BASLIK.items():
        alan[hedef] = ""
        for ad in adlar:
            if kucuk.get(ad):
                alan[hedef] = kucuk[ad]
                kullanilan.add(ad)
                break
    alan["vkn"] = _rakam(alan["vkn"])
    alan["tckn"] = _rakam(alan["tckn"])
    alan["mersis"] = _rakam(alan["mersis"])
    # Logo'da tek "vergi no" sütunu olur: 11 haneli değer kimlik numarasıdır.
    if len(alan["vkn"]) == 11 and not alan["tckn"]:
        alan["tckn"], alan["vkn"] = alan["vkn"], ""
    alan["tur"] = _tur(alan["tur"]) or ("GERCEK" if alan["tckn"] and not alan["vkn"] else "TUZEL" if alan["vkn"] else "")
    alan["diger"] = {k: v for k, v in kucuk.items() if v and k not in kullanilan and not any(k in adlar for adlar in _BASLIK.values())}
    return alan


def _kodlar(session: Session) -> tuple[set, set]:
    firma = set(session.execute(text("SELECT firma_no FROM ref_logo_firm")).scalars().all())
    sektor = set(session.execute(text("SELECT code FROM ref_sector")).scalars().all())
    return firma, sektor


def satir_sorunlari(alan: dict, kodlar: tuple[set, set]) -> list[str]:
    sorun = []
    if not alan["unvan"]:
        sorun.append("UNVAN_BOS")
    if not alan["vkn"] and not alan["tckn"]:
        sorun.append("KIMLIK_YOK")
    if alan["vkn"] and not vkn_gecerli(alan["vkn"]):
        sorun.append("VKN_GECERSIZ")
    if alan["tckn"] and not tckn_gecerli(alan["tckn"]):
        sorun.append("TCKN_GECERSIZ")
    if alan["mersis"] and not mersis_bicim_uygun(alan["mersis"]):
        sorun.append("MERSIS_GECERSIZ")
    if not alan["tur"]:
        sorun.append("TUR_BELIRSIZ")
    if not alan["firma_no"] or not alan["sektor"]:
        sorun.append("KAPSAM_YOK")
    elif alan["firma_no"] not in kodlar[0] or alan["sektor"] not in kodlar[1]:
        sorun.append("KAPSAM_TANIMSIZ")
    return sorun


def _capraz(session: Session, parti: str) -> None:
    """Satırlar arası sorunları yeniden hesaplar. Terfi etmiş ve atlanmış satırlara dokunmaz."""
    for kod in ("KIMLIK_COK_UNVAN", "UNVAN_COK_KIMLIK"):
        session.execute(
            text("UPDATE aktarim_satir SET sorunlar = array_remove(sorunlar, :kod) WHERE parti_id = :p AND durum IN ('TEMIZ', 'SORUNLU')"),
            {"kod": kod, "p": parti},
        )
    for sutun in ("vkn", "tckn"):
        session.execute(
            text(
                f"""
                UPDATE aktarim_satir s SET sorunlar = array_append(s.sorunlar, 'KIMLIK_COK_UNVAN')
                WHERE s.parti_id = :p AND s.durum IN ('TEMIZ', 'SORUNLU') AND s.{sutun} <> ''
                  AND s.{sutun} IN (
                    SELECT {sutun} FROM aktarim_satir
                    WHERE parti_id = :p AND durum <> 'ATLANDI' AND {sutun} <> ''
                    GROUP BY {sutun} HAVING count(DISTINCT unvan_norm) > 1
                  )
                  AND NOT ('KIMLIK_COK_UNVAN' = ANY (s.sorunlar))
                """
            ),
            {"p": parti},
        )
    session.execute(
        text(
            """
            UPDATE aktarim_satir s SET sorunlar = array_append(s.sorunlar, 'UNVAN_COK_KIMLIK')
            WHERE s.parti_id = :p AND s.durum IN ('TEMIZ', 'SORUNLU') AND s.unvan_norm <> ''
              AND s.unvan_norm IN (
                SELECT unvan_norm FROM aktarim_satir
                WHERE parti_id = :p AND durum <> 'ATLANDI' AND unvan_norm <> '' AND (vkn <> '' OR tckn <> '')
                GROUP BY unvan_norm HAVING count(DISTINCT vkn || '/' || tckn) > 1
              )
            """
        ),
        {"p": parti},
    )
    session.execute(
        text(
            """
            UPDATE aktarim_satir SET durum = CASE WHEN cardinality(sorunlar) = 0 THEN 'TEMIZ' ELSE 'SORUNLU' END
            WHERE parti_id = :p AND durum IN ('TEMIZ', 'SORUNLU')
            """
        ),
        {"p": parti},
    )


def gorur(principal: Principal) -> bool:
    """Ara tablo bütün firmaların verisini taşır: yalnız tüm kapsamlı ana veri birimi görür ve düzeltir.
    BT yöneticisi dosyayı yükler ama satırları görmez."""
    from mdorm.scope import has_tum

    return principal.has("ANA_VERI_BIRIMI") and has_tum(principal)


def _yetki(principal: Principal) -> None:
    if not gorur(principal):
        raise MdormError("YETKI", "Aktarım satırlarını tüm kapsamlı ana veri birimi görür ve düzeltir.", 403)


def _yukleme_yetki(principal: Principal) -> None:
    if not (gorur(principal) or principal.has("BT_YONETICISI")):
        raise MdormError("YETKI", "Dosyayı BT yöneticisi ya da tüm kapsamlı ana veri birimi yükler.", 403)


def yukle(session: Session, principal: Principal, yol: Path, kaynak: str, now: datetime, *, firma_no: str = "", sektor: str = "") -> dict:
    _yukleme_yetki(principal)
    veri = Path(yol).read_bytes()
    ozet = hashlib.sha256(veri).hexdigest()
    if session.execute(text("SELECT 1 FROM aktarim_parti WHERE dosya_ozet = :o"), {"o": ozet}).first():
        raise MdormError("TEKRAR", "Bu dosya daha önce yüklendi.", 409)
    metin = veri.decode("utf-8-sig")
    ilk = metin.splitlines()[0] if metin.strip() else ""
    ayirac = ";" if ilk.count(";") > ilk.count(",") else ("\t" if ilk.count("\t") > ilk.count(",") else ",")
    satirlar = list(csv.DictReader(io.StringIO(metin), delimiter=ayirac))
    if not satirlar:
        raise MdormError("BOS", "Dosyada satır yok.", 422)
    if len(satirlar) > _AZAMI_SATIR:
        raise MdormError("BUYUK", "Dosya çok büyük; parçalara bölün.", 422)
    kodlar = _kodlar(session)
    parti = _new_id()
    session.execute(
        text(
            """
            INSERT INTO aktarim_parti (id, kaynak, dosya, dosya_ozet, satir_sayisi, yukleyen, durum, olusturma)
            VALUES (:id, :kaynak, :dosya, :ozet, :n, :kim, 'YUKLENDI', :now)
            """
        ),
        {"id": parti, "kaynak": kaynak.strip()[:64] or "bilinmiyor", "dosya": Path(yol).name[:200], "ozet": ozet, "n": len(satirlar), "kim": principal.sub, "now": now},
    )
    for sira, ham in enumerate(satirlar, start=2):
        alan = _coz(ham)
        alan["firma_no"] = alan["firma_no"] or firma_no
        alan["sektor"] = alan["sektor"] or sektor
        sorun = satir_sorunlari(alan, kodlar)
        session.execute(
            text(
                """
                INSERT INTO aktarim_satir (id, parti_id, sira, kaynak_anahtar, firma_no, sektor, tur, unvan, unvan_norm,
                                           vkn, tckn, mersis, diger, ham, sorunlar, durum)
                VALUES (:id, :p, :sira, :anahtar, :firma, :sektor, :tur, :unvan, :norm, :vkn, :tckn, :mersis, :diger, :ham, :sorun, :durum)
                """
            ),
            {
                "id": _new_id(), "p": parti, "sira": sira, "anahtar": alan["kaynak_anahtar"], "firma": alan["firma_no"],
                "sektor": alan["sektor"], "tur": alan["tur"], "unvan": alan["unvan"],
                "norm": normalize_title(alan["unvan"]) if alan["unvan"] else "",
                "vkn": alan["vkn"], "tckn": alan["tckn"], "mersis": alan["mersis"], "diger": Jsonb(alan["diger"]),
                "ham": Jsonb({str(k): v for k, v in ham.items() if k is not None}), "sorun": sorun,
                "durum": "SORUNLU" if sorun else "TEMIZ",
            },
        )
    _capraz(session, parti)
    sonuc = ozet_getir(session, parti)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_YUKLENDI",
                 object_ref=f"aktarim:{parti}", detail={"kaynak": kaynak, "satir": len(satirlar), "sorunlu": sonuc["durum"].get("SORUNLU", 0)})
    return sonuc


def ozet_getir(session: Session, parti: str) -> dict:
    durum = dict(session.execute(text("SELECT durum, count(*) FROM aktarim_satir WHERE parti_id = :p GROUP BY durum"), {"p": parti}).all())
    sorun = dict(
        session.execute(
            text("SELECT s, count(*) FROM aktarim_satir, unnest(sorunlar) s WHERE parti_id = :p AND durum = 'SORUNLU' GROUP BY s ORDER BY 2 DESC"),
            {"p": parti},
        ).all()
    )
    tekil = session.execute(
        text("SELECT count(DISTINCT vkn || '/' || tckn) FROM aktarim_satir WHERE parti_id = :p AND durum = 'TEMIZ'"), {"p": parti}
    ).scalar()
    return {"parti": parti, "durum": durum, "sorun": sorun, "temiz_tekil_ortak": tekil}


def duzelt(session: Session, principal: Principal, satir_id: str, degisim: dict, now: datetime) -> dict:
    _yetki(principal)
    row = session.execute(text("SELECT * FROM aktarim_satir WHERE id = :id FOR UPDATE"), {"id": satir_id}).mappings().one_or_none()
    if row is None or row["durum"] in {"TERFI"}:
        raise MdormError("SATIR_YOK", "Düzeltilecek satır yok.", 404)
    alan = {k: row[k] for k in _DUZELTILEBILIR}
    alan["mersis"] = row["mersis"]
    degisen = []
    for k in _DUZELTILEBILIR:
        if k in degisim and degisim[k] is not None:
            yeni = str(degisim[k]).strip()
            if k in {"vkn", "tckn", "mersis"}:
                yeni = _rakam(yeni)
            if k == "tur":
                yeni = _tur(yeni)
            if yeni != alan[k]:
                alan[k] = yeni
                degisen.append(k)
    atla = bool(degisim.get("atla"))
    sorun = satir_sorunlari(alan, _kodlar(session))
    session.execute(
        text(
            """
            UPDATE aktarim_satir SET firma_no = :firma_no, sektor = :sektor, tur = :tur, unvan = :unvan, unvan_norm = :norm,
                   vkn = :vkn, tckn = :tckn, mersis = :mersis, sorunlar = :sorun, durum = :durum,
                   guncelleyen = :kim, guncelleme = :now
            WHERE id = :id
            """
        ),
        {**alan, "norm": normalize_title(alan["unvan"]) if alan["unvan"] else "", "sorun": sorun,
         "durum": "ATLANDI" if atla else ("SORUNLU" if sorun else "TEMIZ"), "kim": principal.sub, "now": now, "id": satir_id},
    )
    _capraz(session, row["parti_id"])
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_DUZELTILDI",
                 object_ref=f"aktarim_satir:{satir_id}", detail={"alanlar": degisen, "atlandi": atla})
    son = session.execute(text("SELECT durum, sorunlar FROM aktarim_satir WHERE id = :id"), {"id": satir_id}).mappings().one()
    return {"id": satir_id, "durum": son["durum"], "sorunlar": list(son["sorunlar"])}


def terfi(session: Session, principal: Principal, parti: str, now: datetime, *, azami: int | None = None) -> dict:
    """Temiz satırları asıl kayda geçirir. Aynı numara tek iş ortağı olur; firmalar ona bağlanır.
    Yükleyen kişi terfi ettiremez (dört göz)."""
    _yetki(principal)
    p = session.execute(text("SELECT * FROM aktarim_parti WHERE id = :id FOR UPDATE"), {"id": parti}).mappings().one_or_none()
    if p is None:
        raise MdormError("PARTI_YOK", "Aktarım partisi yok.", 404)
    if p["yukleyen"] == principal.sub:
        raise MdormError("DORT_GOZ", "Yükleyen kişi terfi ettiremez; ikinci bir kişi gerekir.", 403)
    from mdorm.altin_aday import _istek, _parti_ac

    _istek(session, principal)
    gruplar = session.execute(
        text(
            """
            SELECT vkn, tckn, min(unvan) AS unvan, min(tur) AS tur, max(mersis) AS mersis,
                   array_agg(id ORDER BY sira) AS idler,
                   array_agg(DISTINCT firma_no || '|' || sektor) AS kapsam
            FROM aktarim_satir WHERE parti_id = :p AND durum = 'TEMIZ'
            GROUP BY vkn, tckn ORDER BY min(sira)
            """
        ),
        {"p": parti},
    ).mappings().all()
    acilan = baglanan = 0
    for g in gruplar[: azami or len(gruplar)]:
        tur_, deger = ("VKN", g["vkn"]) if g["vkn"] else ("TCKN", g["tckn"])
        mevcut = session.execute(
            text("SELECT party_id FROM party_identifier WHERE id_type = :t AND id_value = :v AND active"), {"t": tur_, "v": deger}
        ).scalar()
        ciftler = sorted(c.split("|") for c in g["kapsam"])
        if mevcut:
            party_id = mevcut
            for firma, sek in ciftler:
                session.execute(
                    text(
                        """
                        INSERT INTO party_company_link (party_id, firma_no, sektor, logo_clcard_code, logo_logicalref, status)
                        VALUES (:party, :firma, :sektor, NULL, NULL, 'AKTIF')
                        ON CONFLICT DO NOTHING
                        """
                    ),
                    {"party": party_id, "firma": firma, "sektor": sek},
                )
            baglanan += 1
        else:
            row = {
                "tur": g["tur"], "unvan_aday": g["unvan"], "vkn_aday": [g["vkn"]] if g["vkn"] else [],
                "tckn_aday": [g["tckn"]] if g["tckn"] else [],
                "mersis_aday": [g["mersis"]] if g["mersis"] and not g["tckn"] else [],
                "scope_firma": [c[0] for c in ciftler], "scope_sektor": [c[1] for c in ciftler], "oneren": p["yukleyen"],
            }
            party_id = _parti_ac(session, principal, row, now, kaynak_notu=f"Toplu aktarım: {p['kaynak']}", neden="Toplu aktarım terfisi")
            acilan += 1
        session.execute(
            text("UPDATE aktarim_satir SET durum = 'TERFI', party_id = :party, guncelleyen = :kim, guncelleme = :now WHERE id = ANY (:idler)"),
            {"party": party_id, "kim": principal.sub, "now": now, "idler": list(g["idler"])},
        )
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_TERFI",
                 object_ref=f"aktarim:{parti}", detail={"acilan": acilan, "baglanan": baglanan})
    return {"parti": parti, "acilan": acilan, "baglanan": baglanan, **ozet_getir(session, parti)}
