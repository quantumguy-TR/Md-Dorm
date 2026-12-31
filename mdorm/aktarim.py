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
    "UNVAN_COK_KIMLIK": "Aynı şirket unvanı farklı numaralarla geçiyor",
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
            WHERE s.parti_id = :p AND s.durum IN ('TEMIZ', 'SORUNLU') AND s.unvan_norm <> '' AND s.tur = 'TUZEL'
              AND s.unvan_norm IN (
                SELECT unvan_norm FROM aktarim_satir
                WHERE parti_id = :p AND durum <> 'ATLANDI' AND unvan_norm <> '' AND tur = 'TUZEL' AND (vkn <> '' OR tckn <> '')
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


def _ortak_imza(ham: dict) -> tuple[str, str]:
    from mdorm.aktarim_fark import imza

    alan = _coz(ham)
    tam = imza({k: alan[k] for k in ("sektor", "tur", "unvan", "vkn", "tckn", "mersis", "diger")})
    return (tam, tam)


def ham_imza(ham: dict) -> tuple[str, str]:
    """(kararlı, tam) imza: kararlı imza her dökümde ilerleyen hareket tarihlerini dışarıda bırakır."""
    from mdorm.aktarim_fark import HAREKET_ALANLARI, imza

    alan = {str(k).strip().lower(): (v or "").strip() for k, v in (ham or {}).items() if k is not None and str(k).strip()}
    return (imza({k: v for k, v in alan.items() if k not in HAREKET_ALANLARI}), imza(alan))


def yukle(session: Session, principal: Principal, yol: Path, kaynak: str, now: datetime, *, firma_no: str = "", sektor: str = "",
          fark: bool = False) -> dict:
    """fark: yeni dökümün yalnız yeni ve değişen satırlarını yazar (mdorm.aktarim_fark)."""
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
    fk = None
    if fark:
        from mdorm.aktarim_fark import Fark, is_ortagi_onceki

        dosya_firmalar = {(_coz(h)["firma_no"] or firma_no) for h in satirlar}
        fk = Fark(is_ortagi_onceki(session, dosya_firmalar, _ortak_imza))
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
        if fk is not None:
            anahtar = (alan["firma_no"], alan["kaynak_anahtar"]) if alan["kaynak_anahtar"] else None
            karar = fk.karar(anahtar, _ortak_imza(ham))
            if karar is None:
                continue
            if karar:
                sorun.append(karar)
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
    detay = {"kaynak": kaynak, "satir": len(satirlar)}
    if fk is not None:
        from mdorm.aktarim_fark import eskit

        eskit(session, "aktarim_satir", fk.eskiyen, principal.sub, now)
        detay["fark"] = fk.ozet()
    sonuc = ozet_getir(session, parti)
    detay["sorunlu"] = sonuc["durum"].get("SORUNLU", 0)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_YUKLENDI",
                 object_ref=f"aktarim:{parti}", detail=detay)
    if fk is not None:
        sonuc["fark"] = detay["fark"]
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
    from mdorm.party import _next_code

    sonraki = int(_next_code(session).rsplit("-", 1)[1])  # kilidi alır; sıra bu işlem boyunca bizdedir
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
            _kapsam_genislet(session, principal, party_id, ciftler, now, f"Toplu aktarım: {p['kaynak']} firma bağı")
            baglanan += 1
        else:
            row = {
                # 0.1.186: "tuzel" yazıp yalnız T.C. kimlik numarası taşıyan satır kişidir (11.12 aktarımındaki 1.157 kart);
                # kaynak satırın türü (fark anahtarı) değişmez, yalnız açılan kartın türü düzelir.
                "tur": "GERCEK" if g["tckn"] and not g["vkn"] else g["tur"], "unvan_aday": g["unvan"], "vkn_aday": [g["vkn"]] if g["vkn"] else [],
                "tckn_aday": [g["tckn"]] if g["tckn"] else [],
                "mersis_aday": [g["mersis"]] if g["mersis"] and not g["tckn"] else [],
                "scope_firma": [c[0] for c in ciftler], "scope_sektor": [c[1] for c in ciftler], "oneren": p["yukleyen"],
            }
            party_id = _parti_ac(session, principal, row, now, kaynak_notu=f"Toplu aktarım: {p['kaynak']}", neden="Toplu aktarım terfisi", kod=f"BP-{sonraki:07d}")
            sonraki += 1
            acilan += 1
        session.execute(
            text("UPDATE aktarim_satir SET durum = 'TERFI', party_id = :party, guncelleyen = :kim, guncelleme = :now WHERE id = ANY (:idler)"),
            {"party": party_id, "kim": principal.sub, "now": now, "idler": list(g["idler"])},
        )
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_TERFI",
                 object_ref=f"aktarim:{parti}", detail={"acilan": acilan, "baglanan": baglanan})
    return {"parti": parti, "acilan": acilan, "baglanan": baglanan, "kalan_ortak": max(0, len(gruplar) - (azami or len(gruplar))), **ozet_getir(session, parti)}


def _kapsam_genislet(session: Session, principal: Principal, party_id: str, ciftler, now: datetime, neden: str) -> bool:
    """Kayda bağlanan firma/sektör çiftini görünürlük kapsamına da ekler; yeni sürüm yazar.
    Kapsam (scope_sektor, scope_firma) sıra sıra eşleşen iki dizidir."""
    p = session.execute(
        text("SELECT scope_sektor, scope_firma, version FROM party WHERE id = :id FOR UPDATE"), {"id": party_id}
    ).mappings().one()
    sektor, firma = list(p["scope_sektor"] or []), list(p["scope_firma"] or [])
    var = set(zip(sektor, firma))
    eklenen = [(s, f) for f, s in ciftler if len(str(s)) == 2 and (s, f) not in var]
    if not eklenen:
        return False
    for s, f in eklenen:
        sektor.append(s)
        firma.append(f)
        var.add((s, f))
    surum = int(p["version"]) + 1
    session.execute(
        text("UPDATE party SET scope_sektor = :s, scope_firma = :f, version = :v WHERE id = :id"),
        {"s": sektor, "f": firma, "v": surum, "id": party_id},
    )
    session.execute(
        text(
            """
            INSERT INTO entity_version (
              entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
              approved_by, approved_by_position, source, valid_from, recorded_at
            ) VALUES (
              'party', :id, :v, :snap, :diff, :neden, :kim, :poz, :kim, :poz, 'DIS_KAYNAK', :gun, :now
            )
            """
        ),
        {
            "id": party_id, "v": surum,
            "snap": Jsonb({"party_id": party_id, "version": surum, "scope_sektor": sektor, "scope_firma": firma}),
            "diff": Jsonb({"kapsam_eklenen": [list(c) for c in eklenen]}),
            "neden": neden, "kim": principal.sub, "poz": principal.position_code, "gun": now.date(), "now": now,
        },
    )
    return True


def kapsam_onar(session: Session, principal: Principal, now: datetime) -> dict:
    """Firma bağı olup kapsamında o firma/sektör çifti bulunmayan iş ortaklarını onarır (0.1.152 öncesi terfiler)."""
    eksik = session.execute(
        text(
            """
            SELECT l.party_id, array_agg(l.firma_no || '|' || l.sektor ORDER BY l.firma_no, l.sektor) AS ciftler
            FROM party_company_link l JOIN party p ON p.id = l.party_id
            WHERE l.status = 'AKTIF' AND length(l.sektor) = 2
              AND NOT EXISTS (
                SELECT 1 FROM unnest(p.scope_sektor, p.scope_firma) AS k(s, f) WHERE k.s = l.sektor AND k.f = l.firma_no)
            GROUP BY l.party_id ORDER BY l.party_id
            """
        )
    ).mappings().all()
    onarilan = 0
    for r in eksik:
        ciftler = [c.split("|") for c in r["ciftler"]]
        onarilan += _kapsam_genislet(session, principal, r["party_id"], ciftler, now, "Kapsam onarımı: firma bağı kapsama eklendi")
    if onarilan:
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_KAPSAM_ONAR",
                     object_ref="aktarim:kapsam", detail={"onarilan": onarilan})
    return {"onarilan": onarilan}


# --- Kod listeleri: masraf merkezi ve özel kod -------------------------------------------------
# Hedef tabloya terfi bu sürümde yoktur: masraf ağacının ve özel kod sözlüğünün hedef modeli
# kararlaştırılınca eklenir. Burada yükleme, sorun işaretleme ve düzeltme vardır.

KOD_SETLERI = {"masraf_merkezi": "Masraf merkezi", "ozel_kod": "Özel kod"}
KOD_SORUNLARI = {
    "KOD_BOS": "Kod boş",
    "AD_BOS": "Ad ya da açıklama boş",
    "FIRMA_YOK": "Firma numarası yok ya da tanımlı değil",
    "KOD_TEKRAR": "Aynı firmada aynı kod birden çok kez geçiyor",
    "KOD_COK_AD": "Aynı kod firmalar arasında farklı adlarla geçiyor",
    "AD_COK_KOD": "Aynı ad aynı firmada farklı kodlarla geçiyor",
    "BICIM_SEKTOR_YER": "Kod sektör.yer biçiminde değil (iki hane, nokta, dört hane)",
}
_KOD_BASLIK = {
    "kod": ("code", "specode", "kod"),
    "ad": ("definition_", "ad", "aciklama"),
    "firma_no": ("firma_no", "firma"),
    "aktif": ("aktif", "active"),
}
_SEKTOR_YER = re.compile(r"^\d{2}\.\d{4}$")


def _kod_coz(veri_seti: str, ham: dict) -> dict:
    kucuk = {str(k).strip().lower(): (v or "").strip() for k, v in ham.items() if k is not None}
    if veri_seti == "masraf_merkezi":
        kod = kucuk.get("code") or kucuk.get("kod") or ""
        tur = ""
    else:
        kod = kucuk.get("specode") or kucuk.get("kod") or ""
        tur = f"{kucuk.get('codetype', '')}/{kucuk.get('specodetype', '')}".strip("/")
    ad = next((kucuk[a] for a in _KOD_BASLIK["ad"] if kucuk.get(a)), "")
    firma = next((kucuk[a] for a in _KOD_BASLIK["firma_no"] if kucuk.get(a)), "")
    aktif_ham = next((kucuk[a] for a in _KOD_BASLIK["aktif"] if kucuk.get(a)), "").lower()
    aktif = None if not aktif_ham else aktif_ham in {"1", "true", "evet", "e", "aktif"}
    return {"kod": kod, "tur": tur, "ad": ad, "firma_no": firma, "aktif": aktif}


def _kod_sorun(alan: dict, firmalar: set, bicim: bool) -> list[str]:
    sorun = []
    if not alan["kod"]:
        sorun.append("KOD_BOS")
    if not alan["ad"]:
        sorun.append("AD_BOS")
    if alan["firma_no"] not in firmalar:
        sorun.append("FIRMA_YOK")
    if bicim and alan["kod"] and not _SEKTOR_YER.fullmatch(alan["kod"]):
        sorun.append("BICIM_SEKTOR_YER")
    return sorun


def _kod_capraz(session: Session, parti: str) -> None:
    for kod in ("KOD_TEKRAR", "KOD_COK_AD", "AD_COK_KOD"):
        session.execute(
            text("UPDATE aktarim_kod SET sorunlar = array_remove(sorunlar, :k) WHERE parti_id = :p AND durum <> 'ATLANDI'"), {"k": kod, "p": parti}
        )
    kurallar = {
        "KOD_TEKRAR": "(firma_no, tur, kod) IN (SELECT firma_no, tur, kod FROM aktarim_kod WHERE parti_id = :p AND durum <> 'ATLANDI' AND kod <> '' GROUP BY 1, 2, 3 HAVING count(*) > 1)",
        "KOD_COK_AD": "(tur, kod) IN (SELECT tur, kod FROM aktarim_kod WHERE parti_id = :p AND durum <> 'ATLANDI' AND kod <> '' AND ad_norm <> '' GROUP BY 1, 2 HAVING count(DISTINCT ad_norm) > 1)",
        "AD_COK_KOD": "(firma_no, tur, ad_norm) IN (SELECT firma_no, tur, ad_norm FROM aktarim_kod WHERE parti_id = :p AND durum <> 'ATLANDI' AND ad_norm <> '' GROUP BY 1, 2, 3 HAVING count(DISTINCT kod) > 1)",
    }
    for kod, kosul in kurallar.items():
        session.execute(
            text(f"UPDATE aktarim_kod SET sorunlar = array_append(sorunlar, '{kod}') WHERE parti_id = :p AND durum <> 'ATLANDI' AND {kosul}"), {"p": parti}
        )
    session.execute(
        text("UPDATE aktarim_kod SET durum = CASE WHEN cardinality(sorunlar) = 0 THEN 'TEMIZ' ELSE 'SORUNLU' END WHERE parti_id = :p AND durum <> 'ATLANDI'"),
        {"p": parti},
    )


def kod_ozet(session: Session, parti: str) -> dict:
    durum = dict(session.execute(text("SELECT durum, count(*) FROM aktarim_kod WHERE parti_id = :p GROUP BY durum"), {"p": parti}).all())
    sorun = dict(
        session.execute(
            text("SELECT s, count(*) FROM aktarim_kod, unnest(sorunlar) s WHERE parti_id = :p AND durum = 'SORUNLU' GROUP BY s ORDER BY 2 DESC"), {"p": parti}
        ).all()
    )
    return {"parti": parti, "durum": durum, "sorun": sorun}


def yukle_kod(session: Session, principal: Principal, yol: Path, veri_seti: str, kaynak: str, now: datetime, *, firma_no: str = "", sektor_yer: bool = False,
              fark: bool = False) -> dict:
    """sektor_yer: kodların sektör.yer biçiminde olması beklenen özel kod türü için biçim denetimini açar."""
    _yukleme_yetki(principal)
    if veri_seti not in KOD_SETLERI:
        raise MdormError("VERI_SETI", "Veri seti masraf_merkezi ya da ozel_kod olmalıdır.", 422)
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
    firmalar = _kodlar(session)[0]
    fk = None
    if fark:
        from mdorm.aktarim_fark import Fark, kod_onceki

        fk = Fark(kod_onceki(session, veri_seti, {(_kod_coz(veri_seti, h)["firma_no"] or firma_no) for h in satirlar}, ham_imza))
    parti = _new_id()
    session.execute(
        text(
            """
            INSERT INTO aktarim_parti (id, kaynak, dosya, dosya_ozet, satir_sayisi, yukleyen, durum, olusturma, veri_seti)
            VALUES (:id, :kaynak, :dosya, :ozet, :n, :kim, 'YUKLENDI', :now, :set)
            """
        ),
        {"id": parti, "kaynak": kaynak.strip()[:64] or "bilinmiyor", "dosya": Path(yol).name[:200], "ozet": ozet, "n": len(satirlar),
         "kim": principal.sub, "now": now, "set": veri_seti},
    )
    for sira, ham in enumerate(satirlar, start=2):
        alan = _kod_coz(veri_seti, ham)
        alan["firma_no"] = alan["firma_no"] or firma_no
        sorun = _kod_sorun(alan, firmalar, sektor_yer)
        if fk is not None:
            anahtar = (alan["firma_no"], alan["tur"] or "", alan["kod"], alan.get("ust_kod") or "") if alan["kod"] else None
            karar = fk.karar(anahtar, ham_imza(ham), ham)
            if karar is None:
                continue
            if karar:
                sorun.append(karar)
        session.execute(
            text(
                """
                INSERT INTO aktarim_kod (id, parti_id, veri_seti, sira, firma_no, tur, kod, ad, ad_norm, aktif, ham, sorunlar, durum)
                VALUES (:id, :p, :set, :sira, :firma, :tur, :kod, :ad, :norm, :aktif, :ham, :sorun, :durum)
                """
            ),
            {"id": _new_id(), "p": parti, "set": veri_seti, "sira": sira, "firma": alan["firma_no"], "tur": alan["tur"], "kod": alan["kod"],
             "ad": alan["ad"], "norm": normalize_title(alan["ad"]) if alan["ad"] else "", "aktif": alan["aktif"],
             "ham": Jsonb({str(k): v for k, v in ham.items() if k is not None}), "sorun": sorun, "durum": "SORUNLU" if sorun else "TEMIZ"},
        )
    _kod_capraz(session, parti)
    detay = {"kaynak": kaynak, "veri_seti": veri_seti, "satir": len(satirlar)}
    if fk is not None:
        from mdorm.aktarim_fark import eskit

        from mdorm.aktarim_fark import tazele

        eskit(session, "aktarim_kod", fk.eskiyen, principal.sub, now)
        tazele(session, "aktarim_kod", fk.tazelenen)
        detay["fark"] = fk.ozet()
    sonuc = kod_ozet(session, parti)
    detay["sorunlu"] = sonuc["durum"].get("SORUNLU", 0)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_YUKLENDI",
                 object_ref=f"aktarim:{parti}", detail=detay)
    if fk is not None:
        sonuc["fark"] = detay["fark"]
    return sonuc


def duzelt_kod(session: Session, principal: Principal, satir_id: str, degisim: dict, now: datetime) -> dict:
    _yetki(principal)
    row = session.execute(text("SELECT * FROM aktarim_kod WHERE id = :id FOR UPDATE"), {"id": satir_id}).mappings().one_or_none()
    if row is None:
        raise MdormError("SATIR_YOK", "Düzeltilecek satır yok.", 404)
    if row["veri_seti"] not in KOD_SETLERI:
        from mdorm import aktarim_finans, aktarim_uretim

        if row["veri_seti"] in aktarim_finans.FINANS_SETLERI:
            return aktarim_finans.duzelt(session, principal, row, degisim, now)

        return aktarim_uretim.duzelt(session, principal, row, degisim, now)
    alan = {"kod": row["kod"], "ad": row["ad"], "firma_no": row["firma_no"], "tur": row["tur"], "aktif": row["aktif"]}
    degisen = []
    for k in ("kod", "ad", "firma_no"):
        if degisim.get(k) is not None and str(degisim[k]).strip() != alan[k]:
            alan[k] = str(degisim[k]).strip()
            degisen.append(k)
    atla = bool(degisim.get("atla"))
    bicim = "BICIM_SEKTOR_YER" in (row["sorunlar"] or []) or bool(degisim.get("sektor_yer"))
    sorun = _kod_sorun(alan, _kodlar(session)[0], bicim)
    session.execute(
        text(
            """
            UPDATE aktarim_kod SET kod = :kod, ad = :ad, ad_norm = :norm, firma_no = :firma_no, sorunlar = :sorun, durum = :durum,
                   guncelleyen = :kim, guncelleme = :now WHERE id = :id
            """
        ),
        {"kod": alan["kod"], "ad": alan["ad"], "norm": normalize_title(alan["ad"]) if alan["ad"] else "", "firma_no": alan["firma_no"],
         "sorun": sorun, "durum": "ATLANDI" if atla else ("SORUNLU" if sorun else "TEMIZ"), "kim": principal.sub, "now": now, "id": satir_id},
    )
    _kod_capraz(session, row["parti_id"])
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_DUZELTILDI",
                 object_ref=f"aktarim_kod:{satir_id}", detail={"alanlar": degisen, "atlandi": atla})
    son = session.execute(text("SELECT durum, sorunlar FROM aktarim_kod WHERE id = :id"), {"id": satir_id}).mappings().one()
    return {"id": satir_id, "durum": son["durum"], "sorunlar": list(son["sorunlar"])}
