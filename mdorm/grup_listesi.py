"""Grup firma listesi (Vergi No + MERSİS/ticaret sicili Excel'i) yüklemesi.

Kaynak: kullanıcının 14.12.2026'da verdiği "Grup Firma Vergi No / Mersis" çalışma kitabı.
İki sayfa okunur:

* "Vergi No": firma unvanı, vergi numarası, vergi dairesi.
* "Mersis-Ticaret Sicil": merkez ve şube satırları (MERSİS no, sicil no, müdürlük, adres,
  yetkili, yetki şekli, yetki süresi).

Yapılanlar:

1. Her geçerli 10 haneli VKN için grup şirket listesine ÖNERİ açılır (grup_sirket,
   ONAY_BEKLIYOR). VKN düz metin saklanmaz; onayı Veri Yönetimi'nden bir kişi /grup-sirket
   ekranından verir. Onaylanınca aynı VKN'li iş ortağı kartları "grup içi" olur.
2. VKN'si (şahıs işletmesinde TCKN'si) MD-DORM'daki bir iş ortağı kartıyla eşleşen her firma
   için, merkez satırı ve şubeleriyle tarihli bir party_sicil kaydı yazılır (kaynak ELLE,
   kart GRUP_LISTESI). Yetkililer party_sicil_kisi'ye YETKILI olarak yazılır; şube
   yetkilisinin görevi "Şube yetkilisi: <şube>" olur. Kimlik numarası listede yoktur.

Çıktı yalnız sayıdır; unvan, numara ve kişi adı yazılmaz.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.errors import MdormError
from mdorm.security import Principal
from mdorm.validators import tckn_gecerli, vkn_gecerli

KART = "GRUP_LISTESI"
_SURESIZ = ("aksi karar", "süresiz", "suresiz")
_TR = str.maketrans("çğıöşüÇĞİÖŞÜı", "cgiosuCGIOSUi")


def _k(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").translate(_TR).lower())


def _metin(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def _rakam(v: Any) -> str:
    return "".join(ch for ch in _metin(v) if ch.isdigit())


def mersis_duzelt(v: Any) -> tuple[str, bool]:
    """MERSİS 16 hanedir; Excel baştaki sıfırı yutmuşsa geri eklenir. (değer, düzeltildi mi)."""
    r = _rakam(v)
    if 13 <= len(r) < 16:
        return r.zfill(16), True
    return r, False


def tarih_ya_da_metin(v: Any) -> tuple[date | None, str]:
    """Yetki süresi hücresi: tarih, "18.12.2027 tarihine kadar" ya da "Aksi Karar Alınıncaya Kadar"."""
    if isinstance(v, datetime):
        return v.date(), v.strftime("%d.%m.%Y")
    if isinstance(v, date):
        return v, v.strftime("%d.%m.%Y")
    m = _metin(v)
    if not m or m == "-":
        return None, ""
    t = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", m)
    if t:
        try:
            return date(int(t.group(3)), int(t.group(2)), int(t.group(1))), m
        except ValueError:
            return None, m
    return None, m


def _tarih(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return tarih_ya_da_metin(v)[0]


def _il_ilce(adres: str) -> tuple[str, str]:
    m = re.search(r"([A-ZÇĞİÖŞÜa-zçğıöşü. ]+?)\s*/\s*([A-ZÇĞİÖŞÜa-zçğıöşü]+)\s*$", adres or "")
    if not m:
        return "", ""
    return m.group(2).strip().upper(), m.group(1).strip().split(" ")[-1].upper()


def _kisiler(hucre: Any) -> list[str]:
    m = _metin(hucre)
    if not m or "bulunmamaktadır" in m.lower() or "bulunmamaktadir" in m.lower():
        return []
    return [p.strip() for p in m.split(",") if p.strip()]


@dataclass
class Firma:
    unvan: str
    vergi_no: str
    vergi_dairesi: str
    merkez: dict | None = None
    subeler: list[dict] = field(default_factory=list)


@dataclass
class Liste:
    firmalar: list[Firma]
    sorunlar: dict[str, int]
    sicil_satiri: int


def _sayfa(wb, adaylar: tuple[str, ...]) -> list[tuple] | None:
    for ad in wb.sayfalar:
        if any(a in _k(ad) for a in adaylar):
            return wb.satirlar(ad)
    return None


def _baslik_bul(satirlar: list[tuple], anahtarlar: tuple[str, ...]) -> tuple[int, dict[str, int]]:
    for i, r in enumerate(satirlar[:10]):
        harita = {_k(c): j for j, c in enumerate(r) if c is not None}
        if all(any(a in h for h in harita) for a in anahtarlar):
            return i, harita
    raise MdormError("BICIM", "Başlık satırı bulunamadı.", 422)


def _sutun(harita: dict[str, int], *adaylar: str) -> int | None:
    for a in adaylar:
        for h, j in harita.items():
            if a in h:
                return j
    return None


def oku(yol: str | Path) -> Liste:
    from mdorm.xlsx_oku import Kitap

    wb = Kitap(yol)
    sorun: dict[str, int] = {}

    def say(k: str) -> None:
        sorun[k] = sorun.get(k, 0) + 1

    vs = _sayfa(wb, ("vergino",))
    ms = _sayfa(wb, ("mersis", "ticaretsicil"))
    if vs is None or ms is None:
        raise MdormError("BICIM", "'Vergi No' ve 'Mersis-Ticaret Sicil' sayfaları gerekir.", 422)

    vsat = vs
    bi, bh = _baslik_bul(vsat, ("firma", "vergi"))
    c_unvan, c_vkn, c_vd = _sutun(bh, "firma"), _sutun(bh, "vergino"), _sutun(bh, "vergidaire")
    firmalar: list[Firma] = []
    for r in vsat[bi + 1:]:
        unvan = _metin(r[c_unvan]) if c_unvan is not None and c_unvan < len(r) else ""
        if not unvan:
            continue
        vkn = _rakam(r[c_vkn]) if c_vkn is not None and c_vkn < len(r) else ""
        if len(vkn) == 9:  # Excel sayı hücresi baştaki sıfırı yutar
            vkn = "0" + vkn
            say("VKN_BASTAKI_SIFIR")
        if len(vkn) == 10 and not vkn_gecerli(vkn):
            say("VKN_GECERSIZ")
        elif len(vkn) == 11 and not tckn_gecerli(vkn):
            say("TCKN_GECERSIZ")
        elif len(vkn) not in (10, 11):
            say("VKN_BICIM")
        firmalar.append(Firma(unvan, vkn, _metin(r[c_vd]) if c_vd is not None and c_vd < len(r) else ""))

    msat = ms
    mi, mh = _baslik_bul(msat, ("unvan", "mersis"))
    c = {
        "unvan": _sutun(mh, "unvan"), "kurulus": _sutun(mh, "kurulus"), "durum": _sutun(mh, "durum"),
        "mersis": _sutun(mh, "mersis"), "sicil": _sutun(mh, "ticaretsicilno", "sicilno"),
        "mud": _sutun(mh, "mudurlug"), "adres": _sutun(mh, "adres"), "yetkili": _sutun(mh, "yetkili"),
        "sekil": _sutun(mh, "yetkisekli"), "sure": _sutun(mh, "yetkisuresi"),
    }
    vkn_firma = {f.vergi_no: f for f in firmalar}
    adet = 0
    for r in msat[mi + 1:]:
        def h(ad: str) -> Any:
            j = c.get(ad)
            return r[j] if j is not None and j < len(r) else None

        unvan = _metin(h("unvan"))
        if not unvan:
            continue
        adet += 1
        mersis, duz = mersis_duzelt(h("mersis"))
        if duz:
            say("MERSIS_BASTAKI_SIFIR")
        if len(mersis) != 16:
            say("MERSIS_BICIM")
        # MERSİS = 0 + VKN (10) + 5 hane sıra; şahıs işletmesinde TCKN tabanlı.
        anahtar = mersis[1:11] if len(mersis) == 16 else ""
        firma = vkn_firma.get(anahtar)
        if firma is None:
            firma = next((f for f in firmalar if len(f.vergi_no) == 11 and _k(f.unvan) and _k(f.unvan) in _k(unvan)), None)
        if firma is None:
            say("SICIL_FIRMASI_YOK")
            continue
        bitis, sure = tarih_ya_da_metin(h("sure"))
        adres = _metin(h("adres"))
        il, ilce = _il_ilce(adres)
        satir = {
            "unvan": unvan, "mersis_no": mersis, "sicil_no": _metin(h("sicil")), "sicil_mudurlugu": _metin(h("mud")),
            "adres": adres, "il": il, "ilce": ilce, "durum": _metin(h("durum")), "kurulus_tescil": _tarih(h("kurulus")),
            "yetkililer": _kisiler(h("yetkili")), "temsil_sekli": _metin(h("sekil")) if _metin(h("sekil")) != "-" else "",
            "yetki_bitis": bitis, "yetki_suresi": sure,
        }
        merkez = bool(re.search(r"-\s*MERKEZ\s*$", unvan.upper())) or not re.search(r"ŞUBE|İŞLETMESİ|MUAYENE|KAZIM", unvan.upper())
        if merkez and firma.merkez is None:
            firma.merkez = satir
        else:
            firma.subeler.append(satir)
    for f in firmalar:
        if f.merkez is None:
            say("MERKEZ_SATIRI_YOK")
    return Liste(firmalar, sorun, adet)


def _party_bul(session: Session, kimlik: str) -> list[str]:
    tur = "VKN" if len(kimlik) == 10 else "TCKN"
    return [r[0] for r in session.execute(
        text("SELECT DISTINCT party_id FROM party_identifier WHERE id_type = :t AND id_value = :v AND active"),
        {"t": tur, "v": kimlik},
    ).all()]


def maskeli(no: str) -> str:
    return f"{no[:3]}…{no[-3:]}" if len(no) >= 6 else "…"


def _alan(f: Firma) -> dict:
    m = f.merkez or {}
    kisiler: list[dict] = []
    for ad in m.get("yetkililer", []):
        kisiler.append({"ad": ad, "gorev": "Merkez yetkilisi", "temsil": m.get("temsil_sekli", ""),
                        "sure": m.get("yetki_suresi", ""), "bitis": m.get("yetki_bitis")})
    for s in f.subeler:
        for ad in s["yetkililer"]:
            kisiler.append({"ad": ad, "gorev": f"Şube yetkilisi: {s['unvan'][-80:]}", "temsil": s["temsil_sekli"],
                            "sure": s["yetki_suresi"], "bitis": s["yetki_bitis"]})
    musterek = "musterek" in _k(m.get("temsil_sekli", ""))
    return {
        "unvan": m.get("unvan") or f.unvan, "mersis_no": m.get("mersis_no", ""), "vergi_no": f.vergi_no,
        "sicil_no": m.get("sicil_no", ""), "sicil_mudurlugu": m.get("sicil_mudurlugu", ""),
        "merkez_sube": "MERKEZ", "kurulus_tescil": m.get("kurulus_tescil"), "durum": m.get("durum", ""),
        "adres": m.get("adres", ""), "il": m.get("il", ""), "ilce": m.get("ilce", ""), "vergi_dairesi": f.vergi_dairesi,
        "sube_sayisi": len(f.subeler),
        "kayit_turu": "SAHIS_ISLETMESI" if len(f.vergi_no) == 11 else "SIRKET",
        "kisiler": [
            {"tur": "YETKILI", "sira": i + 1, "kimlik_maskeli": "", "ad_unvan": k["ad"], "gorev": k["gorev"],
             "temsil_sekli": k["temsil"], "yetki_baslangic": None, "yetki_suresi": k["sure"],
             "musterek": "EVET" if musterek and k["gorev"] == "Merkez yetkilisi" else "", "pay": "",
             "kisi_turu": "GERCEK", "yetki_bitis": k["bitis"], "yetki_kapsami": "", "teyit_gerekir": True}
            for i, k in enumerate(kisiler)
        ],
        "subeler": [
            {"sira": i + 1, "mersis_no": s["mersis_no"], "unvan": s["unvan"], "sicil_no": s["sicil_no"],
             "sicil_mudurlugu": s["sicil_mudurlugu"], "adres": s["adres"], "il": s["il"], "ilce": s["ilce"],
             "durum": s["durum"], "kurulus_tescil": s["kurulus_tescil"], "terkin_tescil": None}
            for i, s in enumerate(f.subeler)
        ],
    }


def yukle(session: Session, principal: Principal, liste: Liste, now: datetime, *, dosya_adi: str = "") -> dict:
    """Grup listesi önerilerini ve sicil kayıtlarını yazar. Çağıran commit/rollback eder (kuru çalıştırma için)."""
    from mdorm import grup_sirket, sicil

    if not principal.has("VERI_YONETIMI"):
        raise MdormError("YETKI", "Grup firma listesini Veri Yönetimi yükler.", 403)
    sonuc = {
        "firma": len(liste.firmalar), "sicil_satiri": liste.sicil_satiri,
        "grup_oneri": 0, "grup_zaten_acik": 0, "grup_disi_sahis": 0,
        "kart_eslesti": 0, "kart_yok": 0, "kart_cok": 0,
        "sicil_yazildi": 0, "sube": 0, "yetkili": 0, "yetki_bitisi_1_yil_icinde": 0,
        "sorunlar": dict(liste.sorunlar),
    }
    gun = now.date()
    for f in liste.firmalar:
        if len(f.vergi_no) == 10 and vkn_gecerli(f.vergi_no):
            acik = session.execute(
                text("SELECT 1 FROM grup_sirket WHERE vkn_ozet = :o AND durum IN ('ONAY_BEKLIYOR', 'YAYINDA', 'KALDIR_BEKLIYOR')"),
                {"o": grup_sirket.vkn_ozet(f.vergi_no)},
            ).first()
            if acik:
                sonuc["grup_zaten_acik"] += 1
            else:
                grup_sirket.oner(session, principal, f.vergi_no,
                                 f"Grup firma listesi {gun:%d.%m.%Y}: {f.unvan[:80]} ({maskeli(f.vergi_no)})", False, now)
                sonuc["grup_oneri"] += 1
        elif len(f.vergi_no) == 11:
            sonuc["grup_disi_sahis"] += 1
        partiler = _party_bul(session, f.vergi_no) if f.vergi_no else []
        if not partiler:
            sonuc["kart_yok"] += 1
            continue
        if len(partiler) > 1:
            sonuc["kart_cok"] += 1
            continue
        sonuc["kart_eslesti"] += 1
        if f.merkez is None and not f.subeler:
            continue
        alan = _alan(f)
        sicil.kaydet(session, partiler[0], alan, kaynak="ELLE", kart=KART, evidence_id=None,
                     ham={"kaynak": "grup firma listesi", "dosya": dosya_adi[-120:], "sube_sayisi": len(f.subeler)},
                     kaydeden=principal.sub, now=now)
        sonuc["sicil_yazildi"] += 1
        sonuc["sube"] += len(alan["subeler"])
        sonuc["yetkili"] += len(alan["kisiler"])
        sonuc["yetki_bitisi_1_yil_icinde"] += sum(
            1 for k in alan["kisiler"] if k["yetki_bitis"] and gun <= k["yetki_bitis"] <= date(gun.year + 1, gun.month, min(gun.day, 28))
        )
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="GRUP_LISTESI_YUKLE",
                 object_ref="grup_sirket:liste", detail={k: v for k, v in sonuc.items()})
    return sonuc


def bekleyenler(session: Session) -> list[dict]:
    return [dict(r) for r in session.execute(
        text(
            """
            SELECT id, durum, surum, oneren, onaylayan, gerekce, olusturma, guncelleme FROM grup_sirket
             ORDER BY CASE durum WHEN 'ONAY_BEKLIYOR' THEN 0 WHEN 'KALDIR_BEKLIYOR' THEN 1 WHEN 'YAYINDA' THEN 2 ELSE 3 END,
                      olusturma DESC
             LIMIT 500
            """
        )
    ).mappings().all()]
