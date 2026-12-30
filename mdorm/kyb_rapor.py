"""fraud.com KYB Radar tam raporunu sicil kaydı olarak yükleme (0.1.184, 30.12.2026 kullanıcı isteği).

Ücretli rapor (`/v1/sirket/{mersis}`, `/ubo`, `/ag`) sunucuda ayrı bir adımla çekilip JSON dosyaları olarak
saklanır; bu modül API'ye istek ATMAZ, kontör harcamaz. Klasördeki `ara.json`, `sirket.json`, `ubo.json` ve
`ag.json` okunur, VKN eşleşmesi doğrulanır ve `party_sicil` satırı (kaynak KYB_RADAR_ARAMA, kart RAPOR)
yazılır: künye, yönetim/temsilciler, şubeler, süren risk bayrakları (ilan no, aşama, tarih açıklamada) ve
ham yanıtların tamamı (gerçek faydalanıcı ve bağlantı ağı dahil). Altın kayıt değişmez; risk kuralları
yalnız öneri üretir.

Dosyalar ya doğrudan API gövdesi ya da `{"status": 200, "body": {...}}` biçiminde olabilir.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.kyb import BAYRAK, DURUM, KAYNAK, SERH_TUR, esles
from mdorm.security import Principal

KART = "RAPOR"
DOSYALAR = ("ara", "sirket", "ubo", "ag")
_SARGI = ("body", "govde", "yanit", "response")


class RaporHatasi(ValueError):
    pass


def _govde(v: Any) -> Any:
    if isinstance(v, dict):
        for k in _SARGI:
            if k in v and isinstance(v[k], (dict, list)):
                st = v.get("status", v.get("http_status", v.get("durum", 200)))
                if isinstance(st, int) and st != 200:
                    raise RaporHatasi(f"Yanıt başarısız (HTTP {st}).")
                return v[k]
    return v


def oku(klasor: Path) -> dict[str, Any]:
    veri: dict[str, Any] = {}
    for ad in DOSYALAR:
        yol = klasor / f"{ad}.json"
        if not yol.is_file():
            if ad in ("ara", "sirket"):
                raise RaporHatasi(f"{yol.name} yok.")
            veri[ad] = None
            continue
        veri[ad] = _govde(json.loads(yol.read_text(encoding="utf-8-sig")))
    return veri


def _al(d: Any, *anahtarlar: str) -> Any:
    """İlk dolu anahtarı döndürür; düz alan yoksa bir alt sözlükte arar (ör. address.text)."""
    if not isinstance(d, dict):
        return None
    for k in anahtarlar:
        v = d.get(k)
        if v not in (None, "", [], {}):
            return v
    for v in d.values():
        if isinstance(v, dict):
            for k in anahtarlar:
                w = v.get(k)
                if w not in (None, "", [], {}):
                    return w
    return None


def _metin(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        return _metin(_al(v, "text", "full", "full_text", "name", "value", "status"))
    return str(v).strip()


def _tarih(v: Any) -> date | None:
    s = _metin(v)[:10]
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def _liste(d: Any, *anahtarlar: str) -> list[dict]:
    v = _al(d, *anahtarlar)
    if isinstance(v, dict):
        v = _al(v, "items", "list", "data")
    return [x for x in (v or []) if isinstance(x, dict)] if isinstance(v, list) else []


def _kisi(k: dict, sira: int) -> dict:
    gorev = _metin(_al(k, "role", "title", "position", "gorev", "duty"))
    tur = "DENETCI" if "denet" in gorev.casefold() else "YETKILI"
    temsil = _metin(_al(k, "representation", "authority", "signature", "temsil", "authority_type"))
    kimlik = _metin(_al(k, "id_masked", "masked_id", "tckn", "national_id", "identity", "tax_id", "id_no"))
    ad = _metin(_al(k, "name", "full_name", "title_name", "ad_unvan"))
    ilan = _metin(_al(k, "announcement_no", "evidence_announcement_no", "ilan_no"))
    return {
        "tur": tur, "sira": sira, "kimlik_maskeli": kimlik, "ad_unvan": ad, "gorev": gorev,
        "temsil_sekli": temsil, "yetki_baslangic": _tarih(_al(k, "start_date", "since", "date", "appointed_date", "from")),
        "yetki_suresi": "", "musterek": "EVET" if "müşterek" in temsil.casefold() or "musterek" in temsil.casefold() else "",
        "pay": "", "kisi_turu": "TUZEL" if any(x in ad.upper() for x in ("LTD", "A.Ş", "ŞTİ", "ANONİM", "LİMİTED")) else "GERCEK",
        "yetki_bitis": _tarih(_al(k, "end_date", "until", "to")),
        "yetki_kapsami": f"TTSG ilan {ilan}" if ilan else "", "teyit_gerekir": False, "pay_tutar": None, "pay_yuzde": None,
    }


def _ortak(k: dict, sira: int) -> dict:
    ad = _metin(_al(k, "name", "full_name"))
    pay = _al(k, "share_pct", "percentage", "pct", "share")
    yuzde = Decimal(str(pay)) if isinstance(pay, (int, float)) and not isinstance(pay, bool) else None
    tutar = _al(k, "share_amount", "amount")
    tutar = Decimal(str(tutar)) if isinstance(tutar, (int, float)) and not isinstance(tutar, bool) else None
    tip = _metin(_al(k, "type")).casefold()
    ilan = _metin(_al(k, "announcement_no", "ilan_no"))
    return {"tur": "ORTAK", "sira": sira, "kimlik_maskeli": _metin(_al(k, "id_masked", "national_id", "tckn", "tax_id")),
            "ad_unvan": ad, "gorev": "Ortak", "temsil_sekli": "",
            "yetki_baslangic": _tarih(_al(k, "registered_date", "since", "date", "start_date")), "yetki_suresi": "",
            "musterek": "", "pay": f"%{pay}" if pay is not None else "",
            "kisi_turu": "TUZEL" if tip in ("tuzel", "tüzel") else ("GERCEK" if tip else ""), "yetki_bitis": None,
            "yetki_kapsami": f"TTSG ilan {ilan}" if ilan else "", "teyit_gerekir": False, "pay_tutar": tutar, "pay_yuzde": yuzde}


def _serhler(rapor: dict, ara_sirket: dict) -> list[dict]:
    bayraklar = [b for b in _liste(rapor, "risk_flags", "flags") if b.get("active", True)]
    if not bayraklar:  # rapor bayrak listesi vermezse arama sonucundaki süren bayraklar
        bayraklar = [{"flag": b} for b in (ara_sirket.get("active_risk_flags") or []) if isinstance(b, str)]
    sonuc = []
    for i, b in enumerate(bayraklar):
        f = _metin(_al(b, "flag", "type", "name")).lower()
        parca = [f"KYB Radar rapor: süren {BAYRAK.get(f, f.upper())} bayrağı"]
        if b.get("last_stage"):
            parca.append(f"son aşama {_metin(b['last_stage'])}")
        if b.get("first_date"):
            parca.append(f"ilk ilan {_metin(b['first_date'])[:10]}")
        if b.get("last_date") and _metin(b.get("last_date"))[:10] != _metin(b.get("first_date"))[:10]:
            parca.append(f"son ilan {_metin(b['last_date'])[:10]}")
        if b.get("event_count") is not None:
            parca.append(f"olay {b['event_count']}")
        if b.get("evidence_announcement_no"):
            parca.append(f"dayanak ilan no {b['evidence_announcement_no']}")
        # karar_tarihi yalnız aşama karar ise doldurulur; talep bir karar değildir.
        asama = _metin(b.get("last_stage")).lower()
        karar = _tarih(b.get("last_date")) if asama in ("karar", "hukum", "acilis", "acildi") else None
        sonuc.append({"sira": i + 1, "tur": SERH_TUR.get(f, "DIGER"), "aciklama": "; ".join(parca),
                      "karar_tarihi": karar, "muhlet_bitis": None, "mahkeme": "", "durum": "SURUYOR"})
    return sonuc


def alan_uret(veri: dict, vkn: str) -> tuple[dict, dict]:
    ara_sirket, adet = esles(veri["ara"] if isinstance(veri["ara"], dict) else {}, vkn)
    if ara_sirket is None:
        raise RaporHatasi("Arama yanıtında bu VKN ile birebir eşleşen şirket yok.")
    rapor = veri["sirket"] if isinstance(veri["sirket"], dict) else {}
    # Yanıt: üst düzeyde company{...} ile management, shareholders, branches, risk_flags, founding, data_date.
    # Eski/düz biçimde hepsi tek sözlükte olabilir; her alan önce üst düzeyde, sonra company içinde aranır.
    rapor_sirket = rapor.get("company") if isinstance(rapor.get("company"), dict) else rapor
    birlesik = {**rapor_sirket, **{k: v for k, v in rapor.items() if k != "company" and v not in (None, "", [], {})}}
    mersis = _metin(rapor_sirket.get("mersis_no") or rapor.get("mersis_no")) or str(ara_sirket.get("mersis_no") or "")
    if mersis != str(ara_sirket.get("mersis_no") or ""):
        raise RaporHatasi("Rapor MERSİS numarası arama sonucuyla aynı değil.")
    rv = _metin(rapor_sirket.get("tax_id") or rapor.get("tax_id"))
    if rv and rv != vkn:
        raise RaporHatasi("Rapor vergi numarası iş ortağının VKN'si ile aynı değil.")
    durum_kod = _metin(birlesik.get("status")) or str((ara_sirket.get("status") or {}).get("status") or "")
    sermaye = birlesik.get("capital")
    if isinstance(sermaye, dict):
        sermaye = _al(sermaye, "amount", "value", "capital")
    if sermaye is None:
        sermaye = ara_sirket.get("capital")
    tutar = Decimal(str(sermaye)) if isinstance(sermaye, (int, float)) and not isinstance(sermaye, bool) else None
    adres = birlesik.get("address") if isinstance(birlesik.get("address"), dict) else {}
    grup = birlesik.get("group") if isinstance(birlesik.get("group"), dict) else {}
    kurulus = birlesik.get("founding") if isinstance(birlesik.get("founding"), dict) else {}
    nace = _al(kurulus, "nace_code", "nace_codes", "nace") or birlesik.get("nace_code")
    nace_liste = [_metin(n) for n in (nace if isinstance(nace, list) else [nace]) if _metin(n)]
    yonetim = _liste(birlesik, "management", "officers", "directors", "executives", "authorized_persons")
    ortaklar = _liste(birlesik, "shareholders", "partners")
    subeler = _liste(birlesik, "branches")
    serhler = _serhler(birlesik, ara_sirket)
    ubo = veri.get("ubo") if isinstance(veri.get("ubo"), dict) else {}
    ubo_not = ""
    if ubo:
        ubo_not = (f"Gerçek faydalanıcı (KYB Radar): durum {_metin(ubo.get('status')) or '?'}, "
                   f"çözülemeyen %{ubo.get('unresolved_pct', '?')}, eşik %{ubo.get('threshold_pct', ubo.get('threshold', 25))}, "
                   f"kişi {len(ubo.get('beneficial_owners') or [])}")
    alan = {
        "bulunamadi": False,
        "unvan": _metin(birlesik.get("name") or birlesik.get("title")) or str(ara_sirket.get("name") or ""),
        "mersis_no": mersis, "vergi_no": vkn,
        "sicil_no": _metin(birlesik.get("trade_registry_no") or birlesik.get("registry_no")),
        "sicil_mudurlugu": _metin(birlesik.get("registry_office") or birlesik.get("trade_registry_office")),
        "isletme_turu": _metin(_al(kurulus, "legal_form", "type")) or _metin(birlesik.get("legal_form")),
        "vergi_dairesi": _metin(_al(kurulus, "tax_office")) or _metin(birlesik.get("tax_office")),
        "faaliyet_konusu": _metin(_al(kurulus, "nace_description")) or _metin(birlesik.get("nace_description")),
        "nace_ana": nace_liste[0] if nace_liste else "", "nace_kodlari": nace_liste,
        "merkez_sube": "MERKEZ",
        "kurulus_tescil": _tarih(_al(kurulus, "date", "founding_date", "registration_date", "registered_at")
                                 or birlesik.get("founding_date")) if kurulus or birlesik.get("founding_date") else None,
        "durum": DURUM.get(durum_kod, durum_kod.upper()),
        "adres": _metin(_al(adres, "address", "text", "full", "full_text", "line")) if adres else _metin(birlesik.get("address")),
        "il": _metin(adres.get("city")) or _metin(birlesik.get("city")) or str(ara_sirket.get("city") or ""),
        "ilce": _metin(adres.get("district")) or _metin(birlesik.get("district")),
        "sermaye": str(sermaye) if tutar is not None else "", "sermaye_tutar": tutar,
        "sermaye_para_birimi": "TRY" if tutar is not None else "",
        "iflas_konkordato": "; ".join(r["tur"] for r in serhler if r["tur"] in ("IFLAS", "KONKORDATO")),
        "sube_sayisi": len(subeler) if subeler else (grup.get("branch_count") if isinstance(grup.get("branch_count"), int) else None),
        "ortaklik_notu": ubo_not, "kayit_turu": "SIRKET",
        "kisiler": [_kisi(k, i + 1) for i, k in enumerate(yonetim)] + [_ortak(k, i + 1) for i, k in enumerate(ortaklar)],
        "serhler": serhler,
        "subeler": [{"sira": i + 1, "mersis_no": _metin(_al(s, "mersis_no")), "unvan": _metin(_al(s, "name", "title")),
                     "sicil_no": _metin(_al(s, "trade_registry_no")), "sicil_mudurlugu": "", "adres": _metin(_al(s, "address")),
                     "il": _metin(_al(s, "city")), "ilce": _metin(_al(s, "district")),
                     "durum": DURUM.get(_metin(_al(s, "status")), _metin(_al(s, "status")).upper()),
                     "kurulus_tescil": None, "terkin_tescil": None} for i, s in enumerate(subeler)],
    }
    ham = {"kaynak": "fraud.com KYB Radar /v1/sirket + /ubo + /ag (ücretli rapor, dosyadan)",
           "eslesen_sayisi": adet, "sirket": ara_sirket, "rapor": rapor, "ubo": veri.get("ubo"), "ag": veri.get("ag"),
           "data_date": _metin(birlesik.get("data_date"))}
    return alan, ham


def ozet(alan: dict, ham: dict) -> dict:
    ag = ham.get("ag") if isinstance(ham.get("ag"), dict) else {}
    return {"unvan": alan["unvan"], "mersis_no": alan["mersis_no"], "sicil_no": alan["sicil_no"], "sirket_durumu": alan["durum"],
            "il": alan["il"], "ilce": alan["ilce"], "adres": alan["adres"], "sermaye": alan["sermaye"],
            "kisi": sum(k["tur"] != "ORTAK" for k in alan["kisiler"]), "ortak": sum(k["tur"] == "ORTAK" for k in alan["kisiler"]),
            "sube": len(alan["subeler"]), "serh": [f"{r['tur']}: {r['aciklama']}" for r in alan["serhler"]],
            "ubo": alan["ortaklik_notu"], "ag_baglanti": len(_liste(ag, "links", "edges", "connections", "companies", "nodes")),
            "data_date": ham.get("data_date"),
            "risk": (ham.get("sirket") or {}).get("risk_score")}


def yukle(session: Session, principal: Principal, now: datetime, *, party_id: str, klasor: Path,
          kuru: bool = False) -> dict:
    from mdorm.sicil import kaydet

    p = session.execute(text(
        """SELECT p.id, p.party_type, i.id_value AS vkn FROM party p
           JOIN party_identifier i ON i.party_id = p.id AND i.id_type = 'VKN' AND i.active
           WHERE p.id = :p ORDER BY i.id_value LIMIT 1"""), {"p": party_id}).mappings().one_or_none()
    if p is None:
        raise RaporHatasi("İş ortağı ya da etkin VKN'si yok.")
    if p["party_type"] != "TUZEL":
        raise RaporHatasi("Yalnız tüzel kişiler için.")
    alan, ham = alan_uret(oku(klasor), p["vkn"])
    sonuc = {"durum": "KURU" if kuru else "TAMAM", "party_id": party_id, "kaynak": KAYNAK, "kart": KART,
             **ozet(alan, ham)}
    if kuru:
        return sonuc
    sicil_id = kaydet(session, party_id, alan, kaynak=KAYNAK, kart=KART, evidence_id=None, ham=ham,
                      kaydeden=principal.sub, now=now)
    sonuc["sicil_id"] = sicil_id
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SICIL_SORGU",
                 object_ref=f"sicil:kyb-rapor:{party_id}",
                 detail={"sicil_id": sicil_id, "mersis_no": alan["mersis_no"], "kart": KART,
                         "kisi": str(sonuc["kisi"]), "sube": str(sonuc["sube"]), "serh": str(len(alan["serhler"]))})
    session.commit()
    return sonuc
