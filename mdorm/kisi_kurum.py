"""Tekil kişi kartı ile kurum arasındaki yetkili ve ortak bağı (14 Aralık 2026 kullanıcı isteği).

Bir gerçek kişi MD-DORM'da tek party kaydıdır (golden record). Aynı kişi bireysel müşteri
(party_role BIREYSEL_MUSTERI) olabilir ve bir ya da birden çok şirketin imza yetkilisi, ortağı,
ticari mümessili ya da denetçisi olabilir; bu roller kisi_kurum_bag satırlarıyla tutulur.

Bağ önerisi: şirketin güncel sicilindeki (TOBB/MERSİS Şirket Kartı 03/04) gerçek kişi satırı,
adı aynı (normalize) ve TCKN'si maskeli desene uyan TEK gerçek kişi kartıyla eşleşirse ONERI
olarak yazılır; ana veri birimi onaylar (AKTIF) ya da reddeder. Maskesiz satır ya da birden çok
aday öneri üretmez. Kişi kartı yoksa yeni kart açılmaz; sayılır.

Çapraz doğrulama: sözleşme aşamasında yetkilinin ibraz ettiği TCKN ve ad-soyad, sicildeki ad ve
maskeli TCKN deseniyle karşılaştırılır; sonuç party_kimlik_dogrulama'ya SICIL_CAPRAZ yöntemiyle
yazılır. İbraz edilen TCKN saklanmaz ve günlüğe yazılmaz.

Süre takibi: yetki bitiş tarihi geçen ya da şirketin güncel sicilinde artık görünmeyen AKTIF bağ
PASIF olur; kişinin bireysel müşteri rolü ve öteki bağları etkilenmez. Okuma sırasında da süre
dolmuş bağ etkin durumda PASIF gösterilir.

Bağ ve durum olayları yalnız eklenir; güncel durum son olaydır."""

from __future__ import annotations

import re
from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session
from ulid import ULID

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.turkish import normalize_title

ROL = {"YETKILI": "IMZA_YETKILISI", "ORTAK": "ORTAK", "MUMESSIL": "MUMESSIL", "DENETCI": "DENETCI"}
ROL_AD = {"IMZA_YETKILISI": "İmza yetkilisi", "ORTAK": "Ortak", "MUMESSIL": "Ticari mümessil", "DENETCI": "Denetçi"}
DURUM_AD = {"ONERI": "Öneri", "AKTIF": "Aktif", "PASIF": "Pasif", "REDDEDILDI": "Reddedildi"}
KARAR_ROLLERI = frozenset({"ANA_VERI_BIRIMI", "KVKK_SORUMLUSU"})
CAPRAZ_ROLLERI = frozenset({"ANA_VERI_BIRIMI", "KVKK_SORUMLUSU", "HUKUK", "SVC_NEXUS"})


def maske_uyar(maskeli: str, tam: str) -> bool:
    """MERSİS maskeli TCKN deseni (ör. 123*****890) ile tam TCKN uyuşur mu. Desende en az iki açık hane
    yoksa uyuşma sayılmaz."""
    desen = re.sub(r"[^0-9*xX]", "", maskeli or "")
    tam = re.sub(r"\D", "", tam or "")
    if len(desen) != 11 or len(tam) != 11:
        return False
    acik = [i for i, c in enumerate(desen) if c.isdigit()]
    if len(acik) < 2:
        return False
    return all(desen[i] == tam[i] for i in acik)


def _yetki(principal: Principal, roller: frozenset, mesaj: str) -> None:
    if not (set(principal.roles) & roller):
        raise MdormError("YETKI", mesaj, 403)


def _olay(session: Session, bag_id: str, durum: str, neden: str, now: datetime, principal: Principal) -> None:
    session.execute(
        text("INSERT INTO kisi_kurum_bag_olay (id, bag_id, durum, neden, zaman, kaydeden, pozisyon) VALUES (:id, :b, :d, :n, :z, :k, :p)"),
        {"id": str(ULID()), "b": bag_id, "d": durum, "n": neden[:300], "z": now, "k": principal.sub, "p": principal.position_code or ""},
    )


_GUNCEL = """
    SELECT b.*, o.durum, o.neden, o.zaman AS durum_zamani{ek}
      FROM kisi_kurum_bag b
      JOIN LATERAL (SELECT durum, neden, zaman FROM kisi_kurum_bag_olay WHERE bag_id = b.id ORDER BY zaman DESC, id DESC LIMIT 1) o ON true
"""


def _guncel_siciller(session: Session, kurum_party_id: str | None):
    kosul = "AND s.party_id = :k" if kurum_party_id else ""
    return session.execute(
        text(
            f"""
            SELECT DISTINCT ON (s.party_id) s.id, s.party_id, s.kart FROM party_sicil s JOIN party p ON p.id = s.party_id
             WHERE NOT s.bulunamadi AND p.party_type = 'TUZEL' {kosul}
             ORDER BY s.party_id, s.sorgu_zamani DESC, s.id DESC
            """
        ),
        {"k": kurum_party_id} if kurum_party_id else {},
    ).mappings().all()


def oner(session: Session, principal: Principal, now: datetime, *, kurum_party_id: str | None = None) -> dict:
    _yetki(principal, KARAR_ROLLERI | {"BT_YONETICISI"}, "Bağ önerisini ana veri birimi üretir.")
    sayac = {"oneri": 0, "zaten_var": 0, "kisi_karti_yok": 0, "cok_aday": 0, "maskesiz": 0, "tuzel_ortak": 0, "ad_eslesmesi": 0}
    for s in _guncel_siciller(session, kurum_party_id):
        kisiler = session.execute(
            text("SELECT * FROM party_sicil_kisi WHERE sicil_id = :s AND tur = ANY (:t) ORDER BY tur, sira"),
            {"s": s["id"], "t": list(ROL)},
        ).mappings().all()
        for k in kisiler:
            if k["kisi_turu"] == "TUZEL":
                sayac["tuzel_ortak"] += 1
                continue
            desen = re.sub(r"[^0-9*xX]", "", k["kimlik_maskeli"] or "")
            yalniz_ad = False
            if len(desen) != 11 or sum(c.isdigit() for c in desen) < 2:
                if s["kart"] != "GRUP_LISTESI":
                    sayac["maskesiz"] += 1
                    continue
                # Grup firma listesinde kimlik numarası yok: yalnız ad eşleşmesi önerilir, onaylayan kimliği teyit eder.
                yalniz_ad = True
            adaylar = session.execute(
                text(
                    """
                    SELECT p.id, i.id_value FROM party p JOIN party_identifier i ON i.party_id = p.id AND i.id_type = 'TCKN' AND i.active
                     WHERE p.party_type = 'GERCEK' AND p.title_norm = :ad AND p.id <> :kurum
                    """
                ),
                {"ad": normalize_title(k["ad_unvan"] or ""), "kurum": s["party_id"]},
            ).all()
            uyan = [a.id for a in adaylar] if yalniz_ad else [a.id for a in adaylar if maske_uyar(desen, a.id_value)]
            if not uyan:
                sayac["kisi_karti_yok"] += 1
                continue
            if len(set(uyan)) > 1:
                sayac["cok_aday"] += 1
                continue
            kisi = uyan[0]
            var = session.execute(
                text("SELECT 1 FROM kisi_kurum_bag WHERE kisi_party_id = :p AND kurum_party_id = :k AND rol = :r AND (sicil_kisi_id = :sk OR yetki_baslangic IS NOT DISTINCT FROM :bas)"),
                {"p": kisi, "k": s["party_id"], "r": ROL[k["tur"]], "sk": k["id"], "bas": k["yetki_baslangic"]},
            ).first()
            if var:
                sayac["zaten_var"] += 1
                continue
            bag = str(ULID())
            session.execute(
                text(
                    """
                    INSERT INTO kisi_kurum_bag (id, kisi_party_id, kurum_party_id, sicil_kisi_id, rol, temsil_sekli, yetki_baslangic,
                                                yetki_bitis, pay_yuzde, eslesme, kaynak, zaman, kaydeden)
                    VALUES (:id, :kisi, :kurum, :sk, :rol, :temsil, :bas, :bitis, :pay, :eslesme, 'SICIL', :now, :kim)
                    """
                ),
                {"id": bag, "kisi": kisi, "kurum": s["party_id"], "sk": k["id"], "rol": ROL[k["tur"]],
                 "temsil": k["temsil_sekli"] or k["musterek"] or "", "bas": k["yetki_baslangic"], "bitis": k["yetki_bitis"],
                 "pay": k["pay_yuzde"], "now": now, "kim": principal.sub,
                 "eslesme": "ELLE" if yalniz_ad else "MASKE_AD"},
            )
            neden = ("Grup firma listesinde ad tek kişi kartıyla uyuştu; kimlik numarası yok, onaydan önce kimlik teyit edilmeli."
                     if yalniz_ad else "Sicilde ad ve maskeli TCKN deseni tek kişi kartıyla uyuştu.")
            _olay(session, bag, "ONERI", neden, now, principal)
            sayac["oneri"] += 1
            if yalniz_ad:
                sayac["ad_eslesmesi"] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KISI_BAG_ONERI",
                 object_ref=f"party:{kurum_party_id}" if kurum_party_id else "kisi_kurum_bag:tum", detail=sayac)
    return sayac


def karar(session: Session, principal: Principal, bag_id: str, yeni: str, now: datetime, *, neden: str = "") -> dict:
    _yetki(principal, KARAR_ROLLERI, "Bağ önerisini ana veri birimi ya da KVKK sorumlusu onaylar.")
    if yeni not in ("AKTIF", "REDDEDILDI", "PASIF"):
        raise MdormError("BICIM", "Karar AKTIF, REDDEDILDI ya da PASIF olmalıdır.", 422)
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:b))"), {"b": "kisi_kurum_bag:" + bag_id})
    bag = session.execute(text(_GUNCEL.format(ek="") + " WHERE b.id = :b"), {"b": bag_id}).mappings().one_or_none()
    if bag is None:
        raise MdormError("YOK", "Bağ yok.", 404)
    gecis = {"ONERI": {"AKTIF", "REDDEDILDI"}, "AKTIF": {"PASIF"}, "PASIF": {"AKTIF"}, "REDDEDILDI": set()}
    if yeni not in gecis[bag["durum"]]:
        raise MdormError("DURUM", f"{DURUM_AD[bag['durum']]} durumundaki bağ {DURUM_AD[yeni].lower()} yapılamaz.", 409)
    if yeni == "AKTIF" and bag["durum"] == "ONERI" and bag["kaydeden"] == principal.sub:
        raise MdormError("DORT_GOZ", "Öneriyi üreten kullanıcı onaylayamaz.", 403)
    if yeni == "AKTIF" and bag["yetki_bitis"] and bag["yetki_bitis"] < now.date():
        raise MdormError("SURE_DOLDU", "Yetki bitiş tarihi geçmiş bağ aktif yapılamaz.", 409)
    _olay(session, bag_id, yeni, neden or "Elle karar.", now, principal)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KISI_BAG_KARAR",
                 object_ref=f"kisi_kurum_bag:{bag_id}", detail={"onceki": bag["durum"], "yeni": yeni})
    return {"id": bag_id, "durum": yeni}


def yetki_denetle(session: Session, principal: Principal, now: datetime) -> dict:
    """Süresi dolan ya da güncel sicilde artık görünmeyen AKTIF bağları PASIF yapar."""
    _yetki(principal, KARAR_ROLLERI | {"BT_YONETICISI"}, "Yetki süresi denetimini ana veri birimi ya da sistem çalıştırır.")
    bugun = now.date()
    sayac = {"sure_doldu": 0, "sicilde_yok": 0}
    aktif = session.execute(text(_GUNCEL.format(ek="") + " WHERE o.durum = 'AKTIF'")).mappings().all()
    guncel = {r["party_id"]: r["id"] for r in _guncel_siciller(session, None)}
    for b in aktif:
        if b["yetki_bitis"] and b["yetki_bitis"] < bugun:
            _olay(session, b["id"], "PASIF", f"YETKI_SURESI_DOLDU: bitiş {b['yetki_bitis'].isoformat()}", now, principal)
            sayac["sure_doldu"] += 1
            continue
        if b["sicil_kisi_id"]:
            sicil = session.execute(text("SELECT sicil_id FROM party_sicil_kisi WHERE id = :k"), {"k": b["sicil_kisi_id"]}).scalar()
            son = guncel.get(b["kurum_party_id"])
            if son and sicil != son:
                ayni = session.execute(
                    text(
                        """
                        SELECT 1 FROM party_sicil_kisi n JOIN party_sicil_kisi e ON e.id = :k
                         WHERE n.sicil_id = :s AND n.tur = e.tur AND n.ad_unvan = e.ad_unvan AND n.kimlik_maskeli = e.kimlik_maskeli
                        """
                    ),
                    {"k": b["sicil_kisi_id"], "s": son},
                ).first()
                if not ayni:
                    _olay(session, b["id"], "PASIF", "SICILDE_YOK: şirketin güncel sicilinde bu rol görünmüyor.", now, principal)
                    sayac["sicilde_yok"] += 1
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KISI_BAG_YETKI_DENETIMI",
                 object_ref="kisi_kurum_bag:tum", detail=sayac)
    return sayac


def capraz_dogrula(session: Session, principal: Principal, sicil_kisi_id: str, tckn: str, ad_soyad: str, now: datetime, *,
                   dayanak_ref: str = "") -> dict:
    """İbraz edilen TCKN ve ad-soyadı sicildeki ad ve maskeli desenle karşılaştırır. TCKN saklanmaz."""
    _yetki(principal, CAPRAZ_ROLLERI, "Çapraz doğrulamayı ana veri birimi, hukuk, KVKK sorumlusu ya da servis hesabı yapar.")
    from mdorm.validators import tckn_gecerli

    tckn = re.sub(r"\D", "", tckn or "")
    if not tckn_gecerli(tckn):
        raise MdormError("TCKN_GECERSIZ", "İbraz edilen TCKN geçersiz.", 422)
    k = session.execute(
        text("SELECT k.*, s.party_id AS kurum FROM party_sicil_kisi k JOIN party_sicil s ON s.id = k.sicil_id WHERE k.id = :k"),
        {"k": sicil_kisi_id},
    ).mappings().one_or_none()
    if k is None:
        raise MdormError("YOK", "Sicil satırı yok.", 404)
    ad_uyar = normalize_title(ad_soyad or "") == normalize_title(k["ad_unvan"] or "")
    desen_uyar = maske_uyar(k["kimlik_maskeli"], tckn)
    sonuc = "DOGRULANDI" if ad_uyar and desen_uyar else "ESLESMEDI"
    kisi = session.execute(
        text("SELECT p.id FROM party p JOIN party_identifier i ON i.party_id = p.id WHERE p.party_type = 'GERCEK' AND i.id_type = 'TCKN' AND i.active AND i.id_value = :t"),
        {"t": tckn},
    ).scalar()
    bag_id = None
    if kisi:
        session.execute(
            text(
                """
                INSERT INTO party_kimlik_dogrulama (id, party_id, yontem, saglayici, sonuc, ad_soyad_eslesti, dogum_tarihi_eslesti,
                  kimlik_karti_gecerli, yabanci_kimlik, uavt_kodu, il, ilce, dayanak, dayanak_ref, kanit_ref, zaman, kaydeden, pozisyon)
                VALUES (:id, :p, 'SICIL_CAPRAZ', 'TOBB/MERSİS sicili', :sonuc, :ad, NULL, NULL, false, '', '', '', 'SOZLESME', :dref, :kref, :now, :kim, :poz)
                """
            ),
            {"id": str(ULID()), "p": kisi, "sonuc": sonuc, "ad": ad_uyar, "dref": (dayanak_ref or "")[:200],
             "kref": f"party_sicil_kisi:{sicil_kisi_id}", "now": now, "kim": principal.sub, "poz": principal.position_code or ""},
        )
        if sonuc == "DOGRULANDI" and k["tur"] in ROL and k["kurum"] != kisi:
            var = session.execute(
                text(_GUNCEL.format(ek="") + " WHERE b.kisi_party_id = :p AND b.sicil_kisi_id = :sk"), {"p": kisi, "sk": sicil_kisi_id}
            ).mappings().one_or_none()
            if var is None:
                bag_id = str(ULID())
                session.execute(
                    text(
                        """
                        INSERT INTO kisi_kurum_bag (id, kisi_party_id, kurum_party_id, sicil_kisi_id, rol, temsil_sekli, yetki_baslangic,
                                                    yetki_bitis, pay_yuzde, eslesme, kaynak, zaman, kaydeden)
                        VALUES (:id, :kisi, :kurum, :sk, :rol, :temsil, :bas, :bitis, :pay, 'TAM_KIMLIK', 'CAPRAZ', :now, :kim)
                        """
                    ),
                    {"id": bag_id, "kisi": kisi, "kurum": k["kurum"], "sk": sicil_kisi_id, "rol": ROL[k["tur"]],
                     "temsil": k["temsil_sekli"] or k["musterek"] or "", "bas": k["yetki_baslangic"], "bitis": k["yetki_bitis"],
                     "pay": k["pay_yuzde"], "now": now, "kim": principal.sub},
                )
                gecmis = k["yetki_bitis"] and k["yetki_bitis"] < now.date()
                _olay(session, bag_id, "PASIF" if gecmis else "AKTIF",
                      "Çapraz doğrulama: ibraz edilen kimlik sicille uyuştu." + (" Yetki süresi dolmuş." if gecmis else ""), now, principal)
            elif var["durum"] == "ONERI":
                bag_id = var["id"]
                gecmis = var["yetki_bitis"] and var["yetki_bitis"] < now.date()
                _olay(session, bag_id, "PASIF" if gecmis else "AKTIF", "Çapraz doğrulama ile onaylandı.", now, principal)
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="KISI_CAPRAZ_DOGRULAMA",
                 object_ref=f"party_sicil_kisi:{sicil_kisi_id}",
                 detail={"sonuc": sonuc, "ad_eslesti": ad_uyar, "desen_eslesti": desen_uyar, "kisi_karti": bool(kisi), "bag": bag_id})
    return {"sonuc": sonuc, "ad_eslesti": ad_uyar, "desen_eslesti": desen_uyar, "kisi_karti_var": bool(kisi), "bag_id": bag_id}


def bireysel_musteri(session: Session, principal: Principal, party_id: str, now: datetime) -> dict:
    _yetki(principal, KARAR_ROLLERI | {"SVC_NEXUS"}, "Bireysel müşteri rolünü ana veri birimi ya da servis hesabı ekler.")
    tur = session.execute(text("SELECT party_type FROM party WHERE id = :p"), {"p": party_id}).scalar()
    if tur is None:
        raise MdormError("YOK", "Kayıt yok.", 404)
    if tur != "GERCEK":
        raise MdormError("TUR", "Bireysel müşteri rolü yalnız gerçek kişi kartına eklenir.", 422)
    eklendi = session.execute(
        text("INSERT INTO party_role (party_id, role_type) VALUES (:p, 'BIREYSEL_MUSTERI') ON CONFLICT DO NOTHING RETURNING 1"), {"p": party_id}
    ).first() is not None
    if eklendi:
        append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="BIREYSEL_MUSTERI_ROLU",
                     object_ref=f"party:{party_id}", detail={})
    return {"party_id": party_id, "eklendi": eklendi}


def baglar(session: Session, party_id: str, bugun: date) -> list[dict]:
    """Kişi ya da kurum tarafından bağlar; süre dolmuş AKTIF bağ etkin durumda PASIF gösterilir."""
    rows = session.execute(
        text(
            _GUNCEL.format(ek=", kp.*, ku.*")
            + """
            , LATERAL (SELECT title_raw AS kisi_ad, party_type AS kisi_tur FROM party WHERE id = b.kisi_party_id) kp
            , LATERAL (SELECT title_raw AS kurum_ad FROM party WHERE id = b.kurum_party_id) ku
            WHERE b.kisi_party_id = :p OR b.kurum_party_id = :p
            ORDER BY b.rol, b.zaman
            """
        ),
        {"p": party_id},
    ).mappings().all()
    sonuc = []
    for r in rows:
        etkin = r["durum"]
        if etkin == "AKTIF" and r["yetki_bitis"] and r["yetki_bitis"] < bugun:
            etkin = "PASIF"
        sonuc.append({**dict(r), "etkin": etkin, "etkin_ad": DURUM_AD[etkin], "rol_ad": ROL_AD[r["rol"]],
                      "taraf": "kisi" if r["kisi_party_id"] == party_id else "kurum"})
    return sonuc


def oneriler(session: Session, limit: int = 200) -> list[dict]:
    return [dict(r) for r in session.execute(
        text(
            _GUNCEL.format(ek=", kp.*, ku.*")
            + """
            , LATERAL (SELECT title_raw AS kisi_ad, scope_sektor AS kisi_sektor, scope_firma AS kisi_firma FROM party WHERE id = b.kisi_party_id) kp
            , LATERAL (SELECT title_raw AS kurum_ad FROM party WHERE id = b.kurum_party_id) ku
            WHERE o.durum = 'ONERI' ORDER BY b.zaman LIMIT :n
            """
        ),
        {"n": limit},
    ).mappings().all()]
