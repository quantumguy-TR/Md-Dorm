"""İş ortağı huni ve fraud.com KYB risk özeti: Nexus Ana Veri Kalitesi ekranı için (0.1.182, 30.12.2026).

Kullanıcı isteği (30.12.2026): MD-DORM'daki iş ortağı sayıları, fraud.com taraması ve riskli işaretlenen
firmalar Nexus'ta huni ve Venn diyagramıyla gösterilsin; iflas, kayyım ve konkordato bayraklı firmalar
Logo carileriyle birlikte listelensin. Bakiyeyi Nexus Logo'dan kendisi okur; bu uç yalnız MD-DORM bilgisini verir.

Tanımlar:
- Müşteri: Logo'da 120 (Alıcılar) ile başlayan kartı asıl kayda geçmiş (TERFI) iş ortağı.
- Çalışan: 195 (İş avansları), 196 (Personel avansları) ya da 335 (Personele borçlar) kartı asıl kayda
  geçmiş gerçek kişi iş ortağı.
- Taranan: fraud.com KYB Radar araması yapılmış iş ortağı (kaynak KYB_RADAR_ARAMA); bulunan: eşleşen şirket var.
- Riskli: KYB'de süren risk bayrağı olan ya da risk bandı kritik/yüksek olan iş ortağı. MD-DORM'un
  RISK-KURAL-2 önerisi ayrı alan olarak verilir; karar insanda kalır.

Yalnız okur; denetim kaydı yazmaz. Kalite özetiyle aynı Nexus okuyucu belirteci ve hız sınırı kullanılır.
Bu uç firma adı ve kart kodu içerir; Nexus'ta kimin göreceği Nexus ekran izniyle belirlenir.
"""

from __future__ import annotations

import threading
import time
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm import __version__
from mdorm.aktarim import gorur
from mdorm.api import get_principal, get_session
from mdorm.errors import MdormError
from mdorm.kyb import BAYRAK_AD, BANT_SIRA, KAYNAK
from mdorm.security import Principal

router = APIRouter()
YOL = "/api/v1/kyb-ozeti"
OKUYUCU_ROLU = "NEXUS_KALITE_OKUYUCU"
MUSTERI_ONEK = ("120",)
CALISAN_ONEK = ("195", "196", "335")
RISKLI_BANT = ("kritik", "yuksek")
AGIR_BAYRAK = ("iflas", "kayyim", "konkordato")

_ONBELLEK_SN = 60.0
_onbellek: dict[str, tuple[float, dict]] = {}
_kilit = threading.Lock()


def _onek(kod: str, onekler: tuple[str, ...]) -> bool:
    return any((kod or "").startswith(o) for o in onekler)


def hesapla(session: Session, now: datetime | None = None) -> dict:
    """Huni, Venn bölgeleri ve riskli iş ortağı listesi. Yazmaz."""
    now = now or datetime.now(timezone.utc)
    partiler = {r["id"]: dict(r) for r in session.execute(text(
        "SELECT p.id, p.code, p.party_type, p.title_raw, p.grup_ici, "
        "EXISTS (SELECT 1 FROM party_identifier i WHERE i.party_id = p.id AND i.id_type = 'VKN' AND i.active) AS vkn "
        "FROM party p")).mappings()}
    kartlar = list(session.execute(text(
        "SELECT firma_no, kaynak_anahtar AS kart, tur, durum, party_id FROM aktarim_satir WHERE kaynak_anahtar <> ''"
    )).mappings())
    kyb = {r["party_id"]: dict(r) for r in session.execute(text(f"""
        SELECT DISTINCT ON (s.party_id) s.party_id, s.bulunamadi, s.durum,
               s.ham -> 'sirket' -> 'risk_score' ->> 'band' AS bant,
               s.ham -> 'sirket' -> 'risk_score' ->> 'score' AS skor,
               COALESCE(s.ham -> 'sirket' -> 'active_risk_flags', '[]'::jsonb) AS bayraklar,
               s.sorgu_zamani
        FROM party_sicil s WHERE s.kaynak = '{KAYNAK}'
        ORDER BY s.party_id, s.sorgu_zamani DESC, s.id DESC""")).mappings()}
    oneri = dict(session.execute(text(
        "SELECT DISTINCT ON (party_id) party_id, seviye FROM party_risk WHERE tur = 'KURAL' "
        "ORDER BY party_id, zaman DESC, id DESC")).all())

    # Kart düzeyi: (firma, kart) tekil sayılır; aynı kart iki satırda gelmiş olabilir.
    tekil: dict[tuple[str, str], dict] = {}
    p_kart: dict[str, list[tuple[str, str]]] = {}
    for k in kartlar:
        anahtar = (k["firma_no"], k["kart"])
        t = tekil.setdefault(anahtar, {"tur": k["tur"], "bagli": False})
        if k["durum"] == "TERFI" and k["party_id"] in partiler:
            t["bagli"] = True
            p_kart.setdefault(k["party_id"], [])
            if anahtar not in p_kart[k["party_id"]]:
                p_kart[k["party_id"]].append(anahtar)

    def onekli(pid: str, onekler: tuple[str, ...]) -> bool:
        return any(_onek(kart, onekler) for _f, kart in p_kart.get(pid, ()))

    gercek = {pid for pid, p in partiler.items() if p["party_type"] == "GERCEK"}
    tuzel = set(partiler) - gercek
    musteri = {pid for pid in partiler if onekli(pid, MUSTERI_ONEK)}
    calisan = {pid for pid in gercek if onekli(pid, CALISAN_ONEK)}
    taranan = {pid for pid in kyb if pid in partiler}
    bulunan = {pid for pid in taranan if not kyb[pid]["bulunamadi"]}

    def bayrak(pid: str) -> list[str]:
        return [b for b in (kyb[pid]["bayraklar"] or []) if isinstance(b, str)]

    riskli = {pid for pid in bulunan if bayrak(pid) or (kyb[pid]["bant"] or "") in RISKLI_BANT}

    kart_say = Counter()
    for (firma, kart), t in tekil.items():
        kart_say["toplam"] += 1
        kart_say[t["tur"] or "bilinmiyor"] += 1
        kart_say["bagli"] += int(t["bagli"])
        if _onek(kart, MUSTERI_ONEK):
            kart_say["musteri"] += 1
            kart_say["musteri_bagli"] += int(t["bagli"])
        if _onek(kart, CALISAN_ONEK) and t["tur"] == "GERCEK":
            kart_say["calisan"] += 1
    riskli_kart = {a for pid in riskli for a in p_kart.get(pid, ())}

    A, B, C = musteri, tuzel, taranan
    huni = {
        "is_ortagi": len(partiler), "gercek": len(gercek), "tuzel": len(tuzel),
        "calisan": len(calisan), "calisan_musteri": len(calisan & musteri),
        "gercek_musteri": len(gercek & musteri), "gercek_diger": len(gercek - musteri - calisan),
        "logo_bagli": sum(1 for pid in partiler if p_kart.get(pid)),
        "musteri": len(musteri), "tuzel_musteri": len(tuzel & musteri),
        "tuzel_vkn": sum(1 for pid in tuzel if partiler[pid]["vkn"]),
        "tuzel_vkn_yok": sum(1 for pid in tuzel if not partiler[pid]["vkn"]),
        "taranan": len(taranan), "taranan_musteri": len(taranan & musteri),
        "bulunan": len(bulunan), "bulunamadi": len(taranan - bulunan), "tuzel_taranmadi": len(tuzel - taranan),
        "riskli": len(riskli), "riskli_musteri": len(riskli & musteri),
        "riskli_agir_bayrak": sum(1 for pid in riskli if set(bayrak(pid)) & set(AGIR_BAYRAK)),
    }
    venn = {
        "kumeler": {"A": "Müşteri", "B": "Tüzel kişi", "C": "fraud.com'da taranan", "D": "Riskli"},
        "bolgeler": {
            "A_B_C": len(A & B & C), "A_B": len((A & B) - C), "A": len(A - B - C), "B_C": len((B & C) - A),
            "B": len(B - A - C), "A_C": len((A & C) - B), "C": len(C - A - B), "hicbiri": len(set(partiler) - A - B - C),
        },
        "riskli_musteri": len(riskli & musteri), "riskli_musteri_degil": len(riskli - musteri),
    }
    bant = Counter((kyb[pid]["bant"] or "yok") for pid in bulunan)
    bayrak_say = Counter(b for pid in bulunan for b in bayrak(pid))
    firma_kume = Counter("+".join(sorted({f for f, _k in p_kart.get(pid, ())})) or "-" for pid in riskli)
    liste = []
    for pid in sorted(riskli, key=lambda p: (partiler[p]["title_raw"] or "", p)):
        p = partiler[pid]
        liste.append({
            "party_id": pid, "kod": p["code"], "unvan": p["title_raw"], "grup_ici": bool(p["grup_ici"]),
            "musteri": pid in musteri, "bant": kyb[pid]["bant"] or "", "skor": kyb[pid]["skor"],
            "bayraklar": bayrak(pid), "kyb_durum": kyb[pid]["durum"] or "", "oneri": oneri.get(pid),
            "kartlar": [{"firma_no": f, "kart_kodu": k} for f, k in sorted(p_kart.get(pid, ()))],
        })
    son = max((v["sorgu_zamani"] for v in kyb.values() if v["sorgu_zamani"]), default=None)
    return {
        "surum": 1,
        "olcum_zamani": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mdorm_surum": __version__,
        "son_kyb_sorgusu": son.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if son else None,
        "tanimlar": {
            "musteri_onek": list(MUSTERI_ONEK), "calisan_onek": list(CALISAN_ONEK), "riskli_bant": list(RISKLI_BANT),
            "riskli": "Süren risk bayrağı olan ya da risk bandı kritik/yüksek olan, fraud.com'da bulunan iş ortağı.",
        },
        "huni": huni,
        "kart": {"toplam": kart_say["toplam"], "gercek": kart_say["GERCEK"], "tuzel": kart_say["TUZEL"],
                 "tur_bilinmiyor": kart_say["bilinmiyor"], "bagli": kart_say["bagli"], "musteri": kart_say["musteri"],
                 "musteri_bagli": kart_say["musteri_bagli"], "calisan": kart_say["calisan"], "riskli": len(riskli_kart)},
        "venn": venn,
        "bant": {b: bant.get(b, 0) for b in (*BANT_SIRA, "yok")},
        "bayrak": {b: bayrak_say.get(b, 0) for b in BAYRAK_AD},
        "riskli_bant": dict(Counter(kyb[pid]["bant"] or "yok" for pid in riskli)),
        "riskli_oneri": dict(Counter(oneri.get(pid) or "yok" for pid in riskli)),
        "riskli_firma_kumesi": dict(firma_kume),
        "riskli_liste": liste,
        "notlar": [
            "fraud.com verisi Ticaret Sicili Gazetesi ilanlarından derlenir; resmî sicil kaydı yerine geçmez.",
            "Riskli işareti öneridir; bayrak ve eşleşme doğrulanmadan kesin risk sayılmamalıdır.",
            "Gerçek kişiler fraud.com şirket taramasının kapsamında değildir.",
        ],
    }


def onbellekli(session: Session) -> dict:
    anahtar = str(session.get_bind().url)
    with _kilit:
        kayit = _onbellek.get(anahtar)
        if kayit and time.monotonic() - kayit[0] < _ONBELLEK_SN:
            return kayit[1]
        sonuc = hesapla(session)
        _onbellek[anahtar] = (time.monotonic(), sonuc)
        return sonuc


def onbellek_temizle() -> None:
    with _kilit:
        _onbellek.clear()


@router.get(YOL)
def kyb_ozeti(request: Request, session: Session = Depends(get_session), principal: Principal = Depends(get_principal)):
    if principal.has(OKUYUCU_ROLU):
        if not request.app.state.nexus_okuyucu_rate.allow(principal.sub):
            raise MdormError("HIZ", "KYB özeti okuma hız sınırı aşıldı.", 429)
    elif not gorur(principal):
        raise MdormError("YETKI", "KYB özetini Nexus okuyucu belirteci ya da grup kapsamlı ana veri birimi okur.", 403)
    return onbellekli(session)
