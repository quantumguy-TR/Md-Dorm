"""Üretim ana verisinin ara tablodan asıl kayda geçişi (13 Aralık 2026 kararı).

Kural: malzeme grup genelinde tekil kayıttır (product); firmalardaki Logo kartları ona
uretim_firma_bag ile bağlanır. Aynı kod ve aynı ad başka firmada varsa var olan kayda bağlanır;
aynı kod farklı adla varsa satır KOD_CAKISMA ile ara tabloda kalır, insan karar verir.
Yalnız "aynı ad farklı kod" sorunu taşıyan satır geçer ve birleştirme adayı diye işaretlenir.
Sabit kıymet firmaya aittir: kodu firma önekiyle yazılır. İş istasyonunun asıl tablosu yoktur.
Asıl tablolarda silme yoktur: geçiş geri alınmaz, yalnız yedekten dönülür. Yükleyen geçiremez."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title

# 11 Aralık 2026 sektör varsayılanı; ekrandan başka sektör verilebilir.
SEKTOR_VARSAYILAN = {"701": "01", "705": "01", "707": "02"}
SEKTOR_DIGER = "90"
SABIT_KIYMET_TURU = "4"   # Logo ITEMS kart türü: sabit kıymet kartı malzeme sayılmaz
GIRDI_SATIRI = "0"        # Logo BOMLINE satır türü: girdi
# 14 Aralık 2026 üretim cevabı (üç aşamalı reçete: yıkama, fırınlama, ambalajlama) ve veriyle sınama:
# tür 1 önceki aşamanın yarı mamul girdisidir (bileşen), tür 3 yan üründür (çıktı, bileşen değil), tür 4 ana çıktı.
BILESEN_TURLERI = frozenset({"0", "1"})
CIKTI_TURLERI = frozenset({"3", "4"})
_HAREKET_AY = 24
_YEREL = ZoneInfo("Europe/Istanbul")   # ekranda gösterilen saat
_DILIM = 2_000


class _Geri(Exception):
    pass


def _id() -> str:
    from mdorm.aktarim import _new_id

    return _new_id()


def _tarih(deger) -> date | None:
    try:
        return date.fromisoformat(str(deger or "")[:10])
    except ValueError:
        return None


def _sayi(deger) -> Decimal | None:
    try:
        d = round(Decimal(str(deger or "").replace(",", ".")), 4)   # bom_line.quantity numeric(18, 4)
    except (InvalidOperation, ValueError):
        return None
    return d if d > 0 else None


def _satirlar(session: Session, firma: str, veri_seti: str, ek: str = "") -> list:
    return session.execute(
        text(
            f"""
            SELECT id, sira, tur, kod, ust_kod, ad, ad_norm, aktif, ham, sorunlar, durum
            FROM aktarim_kod WHERE veri_seti = :s AND firma_no = :f {ek} ORDER BY parti_id, sira
            """
        ),
        {"s": veri_seti, "f": firma},
    ).mappings().all()


def _gecer(row) -> bool:
    return row["durum"] == "TEMIZ" or (row["durum"] == "SORUNLU" and set(row["sorunlar"] or []) <= {"AD_COK_KOD"})


def _isaretle(session: Session, idler: list, hedefler: list, principal: Principal, now: datetime) -> None:
    for i in range(0, len(idler), _DILIM):
        session.execute(
            text("UPDATE aktarim_kod SET durum = 'TERFI', hedef_id = :h, guncelleyen = :kim, guncelleme = :now WHERE id = :id"),
            [{"h": h, "id": d, "kim": principal.sub, "now": now} for d, h in zip(idler[i:i + _DILIM], hedefler[i:i + _DILIM])],
        )


def _cakisma(session: Session, idler: list) -> None:
    if idler:
        session.execute(
            text("UPDATE aktarim_kod SET durum = 'SORUNLU', sorunlar = array_append(array_remove(sorunlar, 'KOD_CAKISMA'), 'KOD_CAKISMA') WHERE id = ANY (:i)"),
            {"i": idler},
        )


def _ortak(principal: Principal, now: datetime, yukleyen: str) -> dict:
    return {"now": now, "bugun": now.date(), "isteyen": yukleyen, "isteyen_poz": "POZ-BT-01",
            "onay": principal.sub, "onay_poz": principal.position_code}


def _malzeme(session: Session, principal: Principal, firma: str, sektor: str, now: datetime, yukleyen: str, azami: int | None) -> dict:
    sonuc = {"acilan": 0, "baglanan": 0, "birlestirme_adayi": 0, "kod_cakismasi": 0, "sabit_kiymet_karti": 0, "sorunlu_kalan": 0, "kalan": 0}
    bagli = set(session.execute(text("SELECT logo_kod FROM uretim_firma_bag WHERE tablo = 'product' AND firma_no = :f"), {"f": firma}).scalars())
    aday, gorulen = [], set()
    for r in _satirlar(session, firma, "malzeme", "AND durum IN ('TEMIZ', 'SORUNLU')"):
        if r["tur"] == SABIT_KIYMET_TURU:
            sonuc["sabit_kiymet_karti"] += 1
        elif not _gecer(r) or r["kod"] in gorulen:
            sonuc["sorunlu_kalan"] += 1
        elif r["kod"] not in bagli:
            gorulen.add(r["kod"])
            aday.append(r)
    if azami is not None:
        sonuc["kalan"] = max(0, len(aday) - azami)
        aday = aday[:azami]
    mevcut = {}
    kodlar = [r["kod"] for r in aday]
    for i in range(0, len(kodlar), 10_000):
        for p in session.execute(text("SELECT id, code, title, scope_firma FROM product WHERE code = ANY (:k)"), {"k": kodlar[i:i + 10_000]}).mappings():
            mevcut[p["code"]] = p
    ortak = _ortak(principal, now, yukleyen)
    esik = now.date() - timedelta(days=_HAREKET_AY * 30)
    urun, yasam, bag, idler, hedefler, cakisan = [], [], [], [], [], []
    for r in aday:
        ham = r["ham"] or {}
        son = _tarih(ham.get("son_hareket_tarihi"))
        p = mevcut.get(r["kod"])
        if p is not None and normalize_title(p["title"]) != r["ad_norm"]:
            cakisan.append(r["id"])
            sonuc["kod_cakismasi"] += 1
            continue
        if p is not None:
            pid = p["id"]
            if firma not in (p["scope_firma"] or []):
                session.execute(
                    text("UPDATE product SET scope_firma = array_append(scope_firma, :f), scope_sektor = array_append(scope_sektor, :s), version = version + 1 WHERE id = :id"),
                    {"f": firma, "s": sektor, "id": pid},
                )
            sonuc["baglanan"] += 1
        else:
            pid = _id()
            urun.append({"id": pid, "code": r["kod"], "title": r["ad"], "firma": [firma], "sektor": [sektor], **ortak})
            # Logo'daki pasif işareti tek başına güvenilir değil: son 24 ayda hareket gören kart etkin sayılır.
            etkin = bool(r["aktif"]) or (son is not None and son >= esik)
            yasam.append({"id": _id(), "code": r["kod"], "durum": "AKTIF" if etkin else "DURDURULDU", **ortak})
            sonuc["acilan"] += 1
        adaydir = "AD_COK_KOD" in (r["sorunlar"] or [])
        sonuc["birlestirme_adayi"] += int(adaydir)
        ref = str(ham.get("logicalref") or "")
        bag.append({"tablo": "product", "hedef": pid, "firma": firma, "kod": r["kod"], "ref": int(ref) if ref.isdigit() else None, "tur": r["tur"],
                    "aktif": r["aktif"], "son": son, "aday": adaydir, "satir": r["id"], "now": now, "kim": principal.sub})
        idler.append(r["id"])
        hedefler.append(pid)
    _urun_yaz(session, urun, yasam)
    _bag_yaz(session, bag)
    _isaretle(session, idler, hedefler, principal, now)
    _cakisma(session, cakisan)
    return sonuc


def _urun_yaz(session: Session, urun: list, yasam: list) -> None:
    for i in range(0, len(urun), _DILIM):
        session.execute(
            text(
                """
                INSERT INTO product (id, code, title, status, version, valid_from, recorded_at, scope_sektor, scope_firma,
                                     requested_by, requested_by_position, approved_by, approved_by_position)
                VALUES (:id, :code, :title, 'ONAYLI', 1, :bugun, :now, :sektor, :firma, :isteyen, :isteyen_poz, :onay, :onay_poz)
                """
            ),
            urun[i:i + _DILIM],
        )
        session.execute(
            text(
                """
                INSERT INTO product_lifecycle (id, product_code, life_state, status, version, valid_from, recorded_at,
                                               requested_by, requested_by_position, approved_by, approved_by_position)
                VALUES (:id, :code, :durum, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
                ON CONFLICT (product_code) DO NOTHING
                """
            ),
            yasam[i:i + _DILIM],
        )


KARAR_BAGLA = "BAGLA"   # aynı malzeme: firmadaki kart var olan grup kaydına bağlanır (grup kaydının adı değişmez)
KARAR_AYRI = "AYRI"     # farklı malzeme: firma önekli kodla ayrı kayıt açılır


def karar_listesi(session: Session, firma_no: str, limit: int = 200) -> dict:
    """Kod çakışması yüzünden karar bekleyen malzeme satırları: firmadaki ad ile grup kaydındaki ad yan yana,
    ad benzerliği yüksek olan önce. Yalnız KOD_CAKISMA (ve varsa AD_COK_KOD) taşıyan satırlar listelenir."""
    kosul = """
        k.veri_seti = 'malzeme' AND k.firma_no = :f AND k.durum = 'SORUNLU' AND k.tur <> :sk
        AND 'KOD_CAKISMA' = ANY (k.sorunlar) AND k.sorunlar <@ ARRAY['KOD_CAKISMA', 'AD_COK_KOD']
    """
    toplam = session.execute(text(f"SELECT count(*) FROM aktarim_kod k JOIN product p ON p.code = k.kod WHERE {kosul}"), {"f": firma_no, "sk": SABIT_KIYMET_TURU}).scalar()
    satirlar = session.execute(
        text(
            f"""
            SELECT k.id, k.kod, k.ad, k.tur, p.title AS mevcut_ad, p.scope_firma AS mevcut_firma,
                   round(similarity(lower(k.ad), lower(p.title))::numeric, 2) AS benzerlik,
                   EXISTS (SELECT 1 FROM product a WHERE a.code = :f || '-' || k.kod) AS ayri_dolu
            FROM aktarim_kod k JOIN product p ON p.code = k.kod
            WHERE {kosul}
            ORDER BY similarity(lower(k.ad), lower(p.title)) DESC, k.kod LIMIT :n
            """
        ),
        {"f": firma_no, "sk": SABIT_KIYMET_TURU, "n": limit},
    ).mappings().all()
    return {"firma": firma_no, "toplam": toplam, "satirlar": [dict(r) for r in satirlar]}


def karar_ver(session: Session, principal: Principal, firma_no: str, kararlar: dict, now: datetime, *, sektor: str = "", yetki_denetle: bool = True) -> dict:
    """Kod çakışması satırları için insan kararını uygular. kararlar: aktarim_kod id -> BAGLA | AYRI.
    BAGLA: firmadaki kart var olan grup kaydına bağlanır. AYRI: '<firma>-<kod>' koduyla ayrı kayıt açılır.
    Karar geri alınmaz (asıl kayıtta silme yok). Yükleyen karar veremez."""
    from mdorm.aktarim import _kodlar, _yetki

    if yetki_denetle:
        _yetki(principal)
    firmalar_, sektorler = _kodlar(session)
    sektor = sektor or SEKTOR_VARSAYILAN.get(firma_no, SEKTOR_DIGER)
    if firma_no not in firmalar_ or sektor not in sektorler:
        raise MdormError("KAPSAM_TANIMSIZ", "Firma ya da sektör kodu tanımlı değil.", 422)
    if any(k not in (KARAR_BAGLA, KARAR_AYRI) for k in kararlar.values()):
        raise MdormError("KARAR_GECERSIZ", "Karar BAGLA ya da AYRI olmalı.", 422)
    yukleyen = _yukleyen(session, principal, firma_no, False)
    sonuc = {"firma": firma_no, "baglanan": 0, "ayri_acilan": 0, "atlanan": 0}
    if not kararlar:
        return sonuc
    satirlar = session.execute(
        text(
            """
            SELECT k.id, k.kod, k.ad, k.tur, k.aktif, k.ham, k.sorunlar, p.id AS pid, p.scope_firma
            FROM aktarim_kod k JOIN product p ON p.code = k.kod
            WHERE k.id = ANY (:i) AND k.veri_seti = 'malzeme' AND k.firma_no = :f AND k.durum = 'SORUNLU' AND k.tur <> :sk
              AND 'KOD_CAKISMA' = ANY (k.sorunlar) AND k.sorunlar <@ ARRAY['KOD_CAKISMA', 'AD_COK_KOD']
            ORDER BY k.parti_id, k.sira FOR UPDATE OF k
            """
        ),
        {"i": list(kararlar), "f": firma_no, "sk": SABIT_KIYMET_TURU},
    ).mappings().all()
    sonuc["atlanan"] = len(kararlar) - len(satirlar)
    bagli = set(session.execute(text("SELECT logo_kod FROM uretim_firma_bag WHERE tablo = 'product' AND firma_no = :f"), {"f": firma_no}).scalars())
    ayri_kodlar = [f"{firma_no}-{r['kod']}" for r in satirlar if kararlar[r["id"]] == KARAR_AYRI]
    dolu = set(session.execute(text("SELECT code FROM product WHERE code = ANY (:k)"), {"k": ayri_kodlar}).scalars()) if ayri_kodlar else set()
    ortak = _ortak(principal, now, yukleyen)
    esik = now.date() - timedelta(days=_HAREKET_AY * 30)
    urun, yasam, bag, idler, hedefler = [], [], [], [], []
    for r in satirlar:
        ham = r["ham"] or {}
        son = _tarih(ham.get("son_hareket_tarihi"))
        if r["kod"] in bagli:
            sonuc["atlanan"] += 1
            continue
        if kararlar[r["id"]] == KARAR_BAGLA:
            pid = r["pid"]
            if firma_no not in (r["scope_firma"] or []):
                session.execute(
                    text("UPDATE product SET scope_firma = array_append(scope_firma, :f), scope_sektor = array_append(scope_sektor, :s), version = version + 1 WHERE id = :id"),
                    {"f": firma_no, "s": sektor, "id": pid},
                )
            sonuc["baglanan"] += 1
        else:
            kod = f"{firma_no}-{r['kod']}"
            if kod in dolu:
                sonuc["atlanan"] += 1
                continue
            dolu.add(kod)
            pid = _id()
            urun.append({"id": pid, "code": kod, "title": r["ad"], "firma": [firma_no], "sektor": [sektor], **ortak})
            etkin = bool(r["aktif"]) or (son is not None and son >= esik)
            yasam.append({"id": _id(), "code": kod, "durum": "AKTIF" if etkin else "DURDURULDU", **ortak})
            sonuc["ayri_acilan"] += 1
        bagli.add(r["kod"])
        ref = str(ham.get("logicalref") or "")
        bag.append({"tablo": "product", "hedef": pid, "firma": firma_no, "kod": r["kod"], "ref": int(ref) if ref.isdigit() else None, "tur": r["tur"],
                    "aktif": r["aktif"], "son": son, "aday": "AD_COK_KOD" in (r["sorunlar"] or []), "satir": r["id"], "now": now, "kim": principal.sub})
        idler.append(r["id"])
        hedefler.append(pid)
    _urun_yaz(session, urun, yasam)
    _bag_yaz(session, bag)
    _isaretle(session, idler, hedefler, principal, now)
    if idler:
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_TERFI",
                     object_ref=f"uretim-karar:{firma_no}", detail={k: v for k, v in sonuc.items() if k != "firma"})
    return sonuc


def _bag_yaz(session: Session, bag: list) -> None:
    for i in range(0, len(bag), _DILIM):
        session.execute(
            text(
                """
                INSERT INTO uretim_firma_bag (tablo, hedef_id, firma_no, logo_kod, logo_logicalref, tur, aktif, son_hareket,
                                              birlestirme_adayi, aktarim_kod_id, kayit, kaydeden, teyit_bekleyen_satir)
                VALUES (:tablo, :hedef, :firma, :kod, :ref, :tur, :aktif, :son, :aday, :satir, :now, :kim, :teyit)
                """
            ),
            [{"teyit": 0, **b} for b in bag[i:i + _DILIM]],
        )


def _urun_kodlari(session: Session, firma: str) -> dict:
    """Firmadaki Logo kodu -> grup ürün kodu (asıl kayda geçmiş malzemeler)."""
    return dict(
        session.execute(
            text("SELECT b.logo_kod, p.code FROM uretim_firma_bag b JOIN product p ON p.id = b.hedef_id WHERE b.tablo = 'product' AND b.firma_no = :f"),
            {"f": firma},
        ).all()
    )


def _tur(satir) -> str:
    return str((satir["ham"] or {}).get("satir_turu", GIRDI_SATIRI))


_BOM_BASLIK = """
    INSERT INTO bom_header (id, product_code, version_no, title, status, version, valid_from, recorded_at,
                            requested_by, requested_by_position, approved_by, approved_by_position)
    VALUES (:id, :urun, :surum, :title, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
"""
_BOM_SATIR = """
    INSERT INTO bom_line (id, header_id, component_code, quantity, status, version, valid_from, recorded_at,
                          requested_by, requested_by_position, approved_by, approved_by_position)
    VALUES (:id, :h, :kod, :miktar, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
"""


def _yukleyen(session: Session, principal: Principal, firma_no: str, kuru: bool) -> str:
    yukleyenler = session.execute(
        text("SELECT DISTINCT p.yukleyen FROM aktarim_parti p JOIN aktarim_kod k ON k.parti_id = p.id WHERE k.firma_no = :f AND k.veri_seti IN ('malzeme', 'urun_agaci', 'urun_agaci_satir', 'rota', 'rota_satir', 'sabit_kiymet')"),
        {"f": firma_no},
    ).scalars().all()
    if not yukleyenler:
        raise MdormError("VERI_YOK", "Bu firma için yüklenmiş üretim verisi yok.", 404)
    if not kuru and principal.sub in yukleyenler:
        raise MdormError("DORT_GOZ", "Yükleyen kişi asıl kayda geçiremez; ikinci bir kişi gerekir.", 403)
    return yukleyenler[0]


def recete_tamamla(session: Session, principal: Principal, firma_no: str, now: datetime, *, kuru: bool = False, yetki_denetle: bool = True) -> dict:
    """Satır türü teyidi beklenirken eksik geçmiş reçeteler için yeni reçete sürümü açar (14 Aralık 2026 kararı).
    Yeni sürüm bütün bileşen satırlarını (tür 0 ve 1) taşır; firma bağı yeni sürümü gösterir. Eski sürüm silinmez
    ve değiştirilmez. Bir bileşeni çözülemeyen reçete olduğu gibi kalır. kuru=True yalnız sayar."""
    from mdorm.aktarim import _yetki

    if yetki_denetle:
        _yetki(principal)
    yukleyen = _yukleyen(session, principal, firma_no, kuru)
    sonuc = {"firma": firma_no, "yazildi": not kuru, "acilan": 0, "satir": 0, "eklenen_satir": 0, "bileseni_eksik": 0, "turu_bilinmeyen": 0}
    try:
        with session.begin_nested():
            urunler = _urun_kodlari(session, firma_no)
            satirlar: dict = {}
            for s in _satirlar(session, firma_no, "urun_agaci_satir", "AND durum <> 'ATLANDI'"):
                satirlar.setdefault(s["ust_kod"], []).append(s)
            ortak = _ortak(principal, now, yukleyen)
            surum = dict(session.execute(text("SELECT product_code, max(version_no) FROM bom_header GROUP BY 1")).all())
            baglar = session.execute(
                text(
                    """
                    SELECT b.logo_kod, b.tur, b.aktarim_kod_id, h.product_code, h.title,
                           (SELECT count(*) FROM bom_line l WHERE l.header_id = h.id) AS eski
                    FROM uretim_firma_bag b JOIN bom_header h ON h.id = b.hedef_id
                    WHERE b.tablo = 'bom_header' AND b.firma_no = :f AND b.teyit_bekleyen_satir > 0 ORDER BY b.logo_kod
                    """
                ),
                {"f": firma_no},
            ).mappings().all()
            basliklar, kalemler, guncel, idler, hedefler = [], [], [], [], []
            for b in baglar:
                hepsi = satirlar.get(b["logo_kod"], [])
                girdi = [s for s in hepsi if _tur(s) in BILESEN_TURLERI]
                if any(_tur(s) not in BILESEN_TURLERI | CIKTI_TURLERI for s in hepsi):
                    sonuc["turu_bilinmeyen"] += 1
                    continue
                cozulen = [(s, urunler.get(s["kod"]), _sayi((s["ham"] or {}).get("miktar"))) for s in girdi]
                if not cozulen or any(s["durum"] not in ("TEMIZ", "TERFI") or kod is None or miktar is None for s, kod, miktar in cozulen):
                    sonuc["bileseni_eksik"] += 1
                    continue
                hid = _id()
                surum[b["product_code"]] = surum.get(b["product_code"], 0) + 1
                basliklar.append({"id": hid, "urun": b["product_code"], "surum": surum[b["product_code"]], "title": b["title"], **ortak})
                for s, kod, miktar in cozulen:
                    kalemler.append({"id": _id(), "h": hid, "kod": kod, "miktar": miktar, **ortak})
                    idler.append(s["id"])
                    hedefler.append(hid)
                if b["aktarim_kod_id"]:
                    idler.append(b["aktarim_kod_id"])
                    hedefler.append(hid)
                guncel.append({"h": hid, "f": firma_no, "k": b["logo_kod"], "t": b["tur"]})
                sonuc["acilan"] += 1
                sonuc["satir"] += len(cozulen)
                sonuc["eklenen_satir"] += len(cozulen) - b["eski"]
            for i in range(0, len(basliklar), _DILIM):
                session.execute(text(_BOM_BASLIK), basliklar[i:i + _DILIM])
            for i in range(0, len(kalemler), _DILIM):
                session.execute(text(_BOM_SATIR), kalemler[i:i + _DILIM])
            for i in range(0, len(guncel), _DILIM):
                session.execute(
                    text("UPDATE uretim_firma_bag SET hedef_id = :h, teyit_bekleyen_satir = 0 WHERE tablo = 'bom_header' AND firma_no = :f AND logo_kod = :k AND tur = :t"),
                    guncel[i:i + _DILIM],
                )
            _isaretle(session, idler, hedefler, principal, now)
            if kuru:
                raise _Geri()
            append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_TERFI",
                         object_ref=f"recete-tamamla:{firma_no}", detail={k: v for k, v in sonuc.items() if isinstance(v, int) and not isinstance(v, bool)})
    except _Geri:
        pass
    return sonuc


def _urun_agaci(session: Session, principal: Principal, firma: str, now: datetime, yukleyen: str) -> dict:
    sonuc = {"acilan": 0, "satir": 0, "ana_urun_gecmedi": 0, "bileseni_eksik": 0, "girdisiz": 0, "sorunlu_kalan": 0, "turu_teyit_bekleyen_satir": 0}
    urunler = _urun_kodlari(session, firma)
    satirlar: dict = {}
    for s in _satirlar(session, firma, "urun_agaci_satir", "AND durum <> 'ATLANDI'"):
        satirlar.setdefault(s["ust_kod"], []).append(s)
    ortak = _ortak(principal, now, yukleyen)
    surum = dict(session.execute(text("SELECT product_code, max(version_no) FROM bom_header GROUP BY 1")).all())
    basliklar, kalemler, bag, idler, hedefler = [], [], [], [], []
    for r in _satirlar(session, firma, "urun_agaci", "AND durum IN ('TEMIZ', 'SORUNLU')"):
        if r["durum"] != "TEMIZ":
            sonuc["sorunlu_kalan"] += 1
            continue
        ana = urunler.get(r["ust_kod"])
        if ana is None:
            sonuc["ana_urun_gecmedi"] += 1
            continue
        girdi = [s for s in satirlar.get(r["kod"], []) if _tur(s) in BILESEN_TURLERI]
        diger = [s for s in satirlar.get(r["kod"], []) if _tur(s) not in BILESEN_TURLERI | CIKTI_TURLERI]
        if not girdi:
            sonuc["girdisiz"] += 1
            continue
        cozulen = [(s, urunler.get(s["kod"]), _sayi((s["ham"] or {}).get("miktar"))) for s in girdi]
        if any(s["durum"] not in ("TEMIZ", "TERFI") or kod is None or miktar is None for s, kod, miktar in cozulen):
            sonuc["bileseni_eksik"] += 1
            continue
        sonuc["turu_teyit_bekleyen_satir"] += len(diger)
        hid = _id()
        surum[ana] = surum.get(ana, 0) + 1
        basliklar.append({"id": hid, "urun": ana, "surum": surum[ana], "title": r["ad"] or r["kod"], **ortak})
        for s, kod, miktar in cozulen:
            kalemler.append({"id": _id(), "h": hid, "kod": kod, "miktar": miktar, **ortak})
            idler.append(s["id"])
            hedefler.append(hid)
        bag.append({"tablo": "bom_header", "hedef": hid, "firma": firma, "kod": r["kod"], "ref": None, "tur": r["tur"], "aktif": r["aktif"],
                    "son": None, "aday": False, "satir": r["id"], "now": now, "kim": principal.sub, "teyit": len(diger)})
        idler.append(r["id"])
        hedefler.append(hid)
        sonuc["acilan"] += 1
        sonuc["satir"] += len(cozulen)
    for i in range(0, len(basliklar), _DILIM):
        session.execute(text(_BOM_BASLIK), basliklar[i:i + _DILIM])
    for i in range(0, len(kalemler), _DILIM):
        session.execute(text(_BOM_SATIR), kalemler[i:i + _DILIM])
    _bag_yaz(session, bag)
    _isaretle(session, idler, hedefler, principal, now)
    return sonuc


def _rota(session: Session, principal: Principal, firma: str, now: datetime, yukleyen: str) -> dict:
    sonuc = {"acilan": 0, "operasyon": 0, "kod_cakismasi": 0, "operasyonsuz": 0, "sorunlu_kalan": 0}
    satirlar: dict = {}
    for s in _satirlar(session, firma, "rota_satir", "AND durum = 'TEMIZ'"):
        satirlar.setdefault(s["ust_kod"], []).append(s)
    var = set(session.execute(text("SELECT code FROM routing_header")).scalars())
    ortak = _ortak(principal, now, yukleyen)
    basliklar, islemler, bag, idler, hedefler, cakisan = [], [], [], [], [], []
    for r in _satirlar(session, firma, "rota", "AND durum IN ('TEMIZ', 'SORUNLU')"):
        if r["durum"] != "TEMIZ":
            sonuc["sorunlu_kalan"] += 1
        elif r["kod"] in var:
            cakisan.append(r["id"])
            sonuc["kod_cakismasi"] += 1
        elif not satirlar.get(r["kod"]):
            sonuc["operasyonsuz"] += 1
        else:
            hid = _id()
            var.add(r["kod"])
            basliklar.append({"id": hid, "code": r["kod"], "title": r["ad"], **ortak})
            for sira, s in enumerate(satirlar[r["kod"]], start=1):
                islemler.append({"id": _id(), "h": hid, "seq": sira, "name": s["ad"] or s["kod"], **ortak})
                idler.append(s["id"])
                hedefler.append(hid)
            bag.append({"tablo": "routing_header", "hedef": hid, "firma": firma, "kod": r["kod"], "ref": None, "tur": "", "aktif": r["aktif"],
                        "son": None, "aday": False, "satir": r["id"], "now": now, "kim": principal.sub})
            idler.append(r["id"])
            hedefler.append(hid)
            sonuc["acilan"] += 1
            sonuc["operasyon"] += len(satirlar[r["kod"]])
    if basliklar:
        session.execute(
            text(
                """
                INSERT INTO routing_header (id, code, version_no, title, status, version, valid_from, recorded_at,
                                            requested_by, requested_by_position, approved_by, approved_by_position)
                VALUES (:id, :code, 1, :title, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
                """
            ),
            basliklar,
        )
        session.execute(
            text(
                """
                INSERT INTO routing_operation (id, header_id, seq, name, status, version, valid_from, recorded_at,
                                               requested_by, requested_by_position, approved_by, approved_by_position)
                VALUES (:id, :h, :seq, :name, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
                """
            ),
            islemler,
        )
    _bag_yaz(session, bag)
    _isaretle(session, idler, hedefler, principal, now)
    _cakisma(session, cakisan)
    return sonuc


def _sabit_kiymet(session: Session, principal: Principal, firma: str, now: datetime, yukleyen: str) -> dict:
    sonuc = {"acilan": 0, "iptal_kayit": 0, "sorunlu_kalan": 0}
    bagli = set(session.execute(text("SELECT logo_kod || '|' || tur FROM uretim_firma_bag WHERE tablo = 'fixed_asset' AND firma_no = :f"), {"f": firma}).scalars())
    ortak = _ortak(principal, now, yukleyen)
    varlik, bag, idler, hedefler = [], [], [], []
    for r in _satirlar(session, firma, "sabit_kiymet", "AND durum IN ('TEMIZ', 'SORUNLU')"):
        ham = r["ham"] or {}
        if r["durum"] != "TEMIZ":
            sonuc["sorunlu_kalan"] += 1
            continue
        if str(ham.get("kayit_iptal") or "0").strip() not in ("", "0"):
            sonuc["iptal_kayit"] += 1
            continue
        if f"{r['kod']}|{r['tur']}" in bagli:
            continue
        bagli.add(f"{r['kod']}|{r['tur']}")
        hid = _id()
        kod = f"{firma}-{r['kod']}" + (f"/{r['tur']}" if r["tur"] else "")
        varlik.append({"id": hid, "code": kod, "title": (ham.get("kayit_adi") or "").strip() or r["ad"], **ortak})
        ref = str(ham.get("kayit_logicalref") or ham.get("logicalref") or "")
        bag.append({"tablo": "fixed_asset", "hedef": hid, "firma": firma, "kod": r["kod"], "ref": int(ref) if ref.isdigit() else None, "tur": r["tur"],
                    "aktif": r["aktif"], "son": None, "aday": False, "satir": r["id"], "now": now, "kim": principal.sub})
        idler.append(r["id"])
        hedefler.append(hid)
        sonuc["acilan"] += 1
    for i in range(0, len(varlik), _DILIM):
        session.execute(
            text(
                """
                INSERT INTO fixed_asset (id, code, title, status, version, valid_from, recorded_at,
                                         requested_by, requested_by_position, approved_by, approved_by_position)
                VALUES (:id, :code, :title, 'ONAYLI', 1, :bugun, :now, :isteyen, :isteyen_poz, :onay, :onay_poz)
                """
            ),
            varlik[i:i + _DILIM],
        )
    _bag_yaz(session, bag)
    _isaretle(session, idler, hedefler, principal, now)
    return sonuc


def terfi(session: Session, principal: Principal, firma_no: str, now: datetime, *, sektor: str = "", kuru: bool = False,
          azami: int | None = None, yetki_denetle: bool = True, recete: bool = True) -> dict:
    """Bir firmanın üretim verisini asıl kayda geçirir: malzeme, ürün ağacı, rota, sabit kıymet.
    kuru=True sayar, hiçbir şey yazmaz. azami yalnız malzeme adedini sınırlar; malzeme bitmeden
    ürün ağacına geçilmez. recete=False ürün ağaçlarını ara tabloda bırakır (satır türü teyidi
    beklenirken malzeme, rota ve sabit kıymet geçebilsin diye)."""
    from mdorm.aktarim import _kodlar, _yetki

    if yetki_denetle:
        _yetki(principal)
    firmalar, sektorler = _kodlar(session)
    sektor = sektor or SEKTOR_VARSAYILAN.get(firma_no, SEKTOR_DIGER)
    if firma_no not in firmalar or sektor not in sektorler:
        raise MdormError("KAPSAM_TANIMSIZ", "Firma ya da sektör kodu tanımlı değil.", 422)
    yukleyen = _yukleyen(session, principal, firma_no, kuru)
    sonuc = {"firma": firma_no, "sektor": sektor, "yazildi": not kuru}
    try:
        with session.begin_nested():
            sonuc["malzeme"] = _malzeme(session, principal, firma_no, sektor, now, yukleyen, azami)
            if sonuc["malzeme"]["kalan"] == 0:
                if recete:
                    sonuc["urun_agaci"] = _urun_agaci(session, principal, firma_no, now, yukleyen)
                sonuc["rota"] = _rota(session, principal, firma_no, now, yukleyen)
                sonuc["sabit_kiymet"] = _sabit_kiymet(session, principal, firma_no, now, yukleyen)
            if kuru:
                raise _Geri()
            append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="AKTARIM_TERFI",
                         object_ref=f"uretim:{firma_no}", detail={k: v for k, v in sonuc.items() if isinstance(v, dict)})
    except _Geri:
        pass
    return sonuc


def sayilar(session: Session) -> dict:
    """Asıl kayda geçmiş üretim kayıtları: tablo -> ayrı kayıt sayısı."""
    return dict(session.execute(text("SELECT tablo, count(DISTINCT hedef_id) FROM uretim_firma_bag GROUP BY 1")).all())


# Ürün ağaçları, Logo satır türü 1 ve 3'ün anlamı teyit edilene kadar ekrandan geçirilemiyordu (13 ve 14 Aralık 2026
# kararları). Üretim 14 Aralık 2026'da cevapladı ve kural BILESEN_TURLERI ile koda girdi; kutu yeniden açık.
RECETE_TEYITLI = True


def firmalar(session: Session) -> list:
    """Üretim verisi yüklenmiş firmalar. gecebilir: düğmeyle geçecek satırlar (malzeme, rota, sabit kıymet);
    recete: bekleyen ürün ağaçları (ayrı karar); gecmez: basmakla geçmeyecekler (malzeme sayılmayan sabit kıymet
    kartları ve karar bekleyen sorunlu satırlar); teyit: asıl kayda geçmiş ama satır türü teyidi bekleyen reçeteler."""
    teyit = dict(session.execute(text(
        "SELECT firma_no, count(*) FROM uretim_firma_bag WHERE tablo = 'bom_header' AND teyit_bekleyen_satir > 0 GROUP BY 1")).all())
    son = {}
    for ref, at, detail in session.execute(text(
        """
        SELECT DISTINCT ON (object_ref) object_ref, at, detail FROM audit_log
        WHERE action = 'AKTARIM_TERFI' AND object_ref LIKE 'uretim:%' ORDER BY object_ref, seq DESC
        """)).all():
        son[ref.split(":", 1)[1]] = {"at": at.astimezone(_YEREL), "detail": detail if isinstance(detail, dict) else json.loads(detail or "{}")}
    return [
        {**dict(r), "teyit": teyit.get(r["firma_no"], 0), "son": son.get(r["firma_no"])} for r in session.execute(
            text(
                """
                SELECT firma_no, count(*) FILTER (WHERE durum = 'TERFI') AS gecen,
                       count(*) FILTER (WHERE bekler AND veri_seti <> 'urun_agaci' AND gecer) AS gecebilir,
                       count(*) FILTER (WHERE bekler AND veri_seti = 'urun_agaci') AS recete,
                       count(*) FILTER (WHERE bekler AND veri_seti = 'malzeme' AND tur = :sk) AS sabit_kiymet_karti,
                       count(*) FILTER (WHERE bekler AND veri_seti <> 'urun_agaci' AND NOT gecer AND NOT (veri_seti = 'malzeme' AND tur = :sk)) AS karar,
                       count(*) FILTER (WHERE bekler AND veri_seti = 'malzeme' AND tur <> :sk AND 'KOD_CAKISMA' = ANY (sorunlar)
                                        AND sorunlar <@ ARRAY['KOD_CAKISMA', 'AD_COK_KOD']) AS cakisma
                FROM (
                  SELECT firma_no, veri_seti, tur, durum, sorunlar, durum IN ('TEMIZ', 'SORUNLU') AS bekler,
                         CASE WHEN veri_seti = 'malzeme'
                              THEN tur <> :sk AND (durum = 'TEMIZ' OR coalesce(sorunlar, '{}') <@ ARRAY['AD_COK_KOD'])
                              WHEN veri_seti = 'sabit_kiymet'
                              THEN durum = 'TEMIZ' AND btrim(coalesce(ham->>'kayit_iptal', '0')) IN ('', '0')
                              ELSE durum = 'TEMIZ' END AS gecer
                  FROM aktarim_kod WHERE veri_seti IN ('malzeme', 'urun_agaci', 'rota', 'sabit_kiymet') AND firma_no <> ''
                ) k
                GROUP BY 1 ORDER BY 1
                """
            ),
            {"sk": SABIT_KIYMET_TURU},
        ).mappings()
    ]
