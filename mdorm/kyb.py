"""fraud.com KYB Radar şirket araması ile sicil önerisi (30 Aralık 2026, kullanıcı isteği).

Yalnız ücretsiz arama ucu (`GET /v1/ara`) kullanılır: kontör düşmez. VKN ile aranır; yanıtta
vergi kimliği birebir eşleşen şirket MERSİS numarası, durum, il, sermaye, süren risk bayrakları ve
risk skoruyla `party_sicil` satırı olarak yazılır (kaynak KYB_RADAR_ARAMA, kart ARAMA).
Sicil, iş ortağı altın kaydını değiştirmez; risk kuralları (mdorm.risk) bu satırdan yalnız
öneri üretir, seviye Satınalma, Finans ya da Hukuk kararıyla belirlenir.

Kaynak Ticaret Sicili Gazetesi ilanlarından derlenmiştir; resmî sicil kaydı yerine geçmez.
Anahtar 15 gün geçerlidir ve yalnız başlıkta gider; dosyası MDORM_KYB_ANAHTAR_DOSYASI.
Sınır IP başına dakikada 60 istektir: varsayılan aralık 1,1 saniye, 429'da Retry-After beklenir.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

from mdorm.auditlog import append_audit
from mdorm.security import Principal
from mdorm.validators import vkn_gecerli

TABAN = "https://api.fraud.com/kyb"
KAYNAK = "KYB_RADAR_ARAMA"
KART = "ARAMA"

DURUM = {"aktif": "AKTIF", "tasfiyede": "TASFIYEDE", "kapanmis": "KAPANMIS",
         "nakil_silinme": "NAKIL_SILINME", "tur_degistirdi": "TUR_DEGISTIRDI"}
# KYB risk bayrağı → party_sicil_serh.tur (mdorm.risk kümeleriyle aynı adlar). Şerh kısıtında
# karşılığı olmayan terkin ve mahkeme DIGER türüyle yazılır, asıl bayrak açıklamada kalır.
BAYRAK = {"konkordato": "KONKORDATO", "iflas": "IFLAS", "kayyim": "KAYYIM", "haciz": "HACIZ",
          "tasfiye": "TASFIYE", "terkin": "TERKIN", "mahkeme": "MAHKEME"}
SERH_TUR = {"konkordato": "KONKORDATO", "iflas": "IFLAS", "kayyim": "KAYYIM", "haciz": "HACIZ", "tasfiye": "TASFIYE"}
_ESLESME_DURUM_SIRASI = ("aktif", "tasfiyede", "tur_degistirdi", "nakil_silinme", "kapanmis")


def _flag(v: str | None) -> bool:
    return str(v or "").strip().lower() in {"1", "true", "evet", "yes"}


@dataclass
class KybAyar:
    etkin: bool = False
    taban: str = TABAN
    anahtar: str = field(default="", repr=False)
    aralik_sn: float = 1.1
    zaman_asimi: float = 30.0
    azami_deneme: int = 5

    def hazir(self) -> bool:
        return bool(self.anahtar)

    def acik(self) -> dict:
        return {"etkin": self.etkin, "taban": self.taban, "anahtar_dosyasi": self.hazir(), "aralik_sn": self.aralik_sn}


def _anahtar_oku(env: dict[str, str]) -> str:
    yol = (env.get("MDORM_KYB_ANAHTAR_DOSYASI") or "").strip()
    if not yol or not Path(yol).is_file():
        return ""
    from mdorm.clm_gate import assert_secret_acl
    from mdorm.errors import ConfigError

    try:
        assert_secret_acl(Path(yol))
    except OSError:
        raise ConfigError("KYB anahtar dosyası okunamadı. Bağlantı kapalıdır.") from None
    for satir in Path(yol).read_text(encoding="utf-8-sig").splitlines():
        s = satir.strip()
        if not s or s.startswith("#"):
            continue
        ad, esit, deger = s.partition("=")
        if esit and ad.strip().lower() in {"anahtar", "api_key", "key"}:
            return deger.strip()
        if not esit:
            return s.removeprefix("Bearer ").strip()
    return ""


def ayar_oku(environ: dict[str, str] | None = None) -> KybAyar:
    env = environ if environ is not None else os.environ
    return KybAyar(
        etkin=_flag(env.get("MDORM_KYB_ENABLED")),
        taban=(env.get("MDORM_KYB_TABAN") or TABAN).rstrip("/"),
        anahtar=_anahtar_oku(env),
        aralik_sn=float((env.get("MDORM_KYB_ARALIK_SN") or "1.1").strip() or "1.1"),
        zaman_asimi=float((env.get("MDORM_KYB_ZAMAN_ASIMI_SN") or "30").strip() or "30"),
    )


class HttpTasima:
    """Canlı taşıma. Anahtar ve hata gövdesi yazılmaz; yönlendirme izlenmez."""

    def __init__(self) -> None:
        import httpx

        self._c = httpx.Client(follow_redirects=False)

    def get(self, url: str, params: dict, headers: dict, timeout: float) -> dict:
        import httpx

        try:
            r = self._c.get(url, params=params, headers=headers, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise TimeoutError("zaman aşımı") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError(type(exc).__name__) from exc
        try:
            b = r.json()
        except ValueError:
            b = None
        return {"status": r.status_code, "body": b, "retry_after": r.headers.get("Retry-After")}

    def close(self) -> None:
        self._c.close()


def ara(ayar: KybAyar, q: str, tasima: Any, *, uyu: Callable[[float], None] = time.sleep) -> dict:
    """Tek arama; 429/503/ağ hatasında bekleyip yeniden dener. Dönüş: durum + gövde."""
    hdr = {"Authorization": f"Bearer {ayar.anahtar}", "Accept": "application/json"}
    son = {"durum": "HATA", "status": 0, "govde": None}
    for deneme in range(ayar.azami_deneme):
        try:
            y = tasima.get(f"{ayar.taban}/v1/ara", {"q": q, "limit": 25}, hdr, ayar.zaman_asimi)
        except (TimeoutError, ConnectionError):
            uyu(min(60.0, 5.0 * (deneme + 1)))
            son = {"durum": "AG", "status": 0, "govde": None}
            continue
        st = y["status"]
        if st == 200 and isinstance(y["body"], dict):
            return {"durum": "TAMAM", "status": 200, "govde": y["body"]}
        if st == 401:
            return {"durum": "ANAHTAR", "status": st, "govde": None}
        if st == 403:
            return {"durum": "YETKI", "status": st, "govde": None}
        if st == 400:
            return {"durum": "GECERSIZ", "status": st, "govde": None}
        if st in (429, 503, 500, 502, 504):
            try:
                bekle = float(y.get("retry_after") or 0)
            except ValueError:
                bekle = 0.0
            uyu(max(bekle, 10.0 * (deneme + 1)) if st == 429 else min(60.0, 5.0 * (deneme + 1)))
            son = {"durum": "SINIR" if st == 429 else "HATA", "status": st, "govde": None}
            continue
        return {"durum": "HATA", "status": st, "govde": None}
    return son


def esles(govde: dict, vkn: str) -> tuple[dict | None, int]:
    """Vergi kimliği birebir aynı şirketler içinden birini seçer (önce aktif). Dönüş: şirket, eşleşen sayısı."""
    adaylar = [c for c in (govde.get("companies") or []) if isinstance(c, dict) and str(c.get("tax_id") or "") == vkn]
    if not adaylar:
        return None, 0

    def sira(c: dict) -> tuple:
        d = str((c.get("status") or {}).get("status") or "")
        return (_ESLESME_DURUM_SIRASI.index(d) if d in _ESLESME_DURUM_SIRASI else 9, str(c.get("mersis_no") or ""))

    return sorted(adaylar, key=sira)[0], len(adaylar)


def alan_uret(sirket: dict | None) -> dict:
    """KYB arama satırını mdorm.sicil.kaydet alanlarına çevirir."""
    if sirket is None:
        return {"bulunamadi": True}
    durum_kod = str((sirket.get("status") or {}).get("status") or "")
    sermaye = sirket.get("capital")
    tutar = Decimal(str(sermaye)) if isinstance(sermaye, (int, float)) and not isinstance(sermaye, bool) else None
    bayraklar = [b for b in (sirket.get("active_risk_flags") or []) if isinstance(b, str)]
    durum = DURUM.get(durum_kod, durum_kod.upper())
    if "terkin" in bayraklar and "TERK" not in durum:
        # Süren terkin bayrağı: risk kuralı R2 (sicil kapalı) durum metnindeki "TERK" ile görür.
        durum = f"{durum} (TERKIN BAYRAGI)".strip()
    return {
        "bulunamadi": False,
        "unvan": str(sirket.get("name") or ""),
        "mersis_no": str(sirket.get("mersis_no") or ""),
        "vergi_no": str(sirket.get("tax_id") or ""),
        "durum": durum,
        "il": str(sirket.get("city") or ""),
        "sermaye": str(sermaye) if tutar is not None else "",
        "sermaye_tutar": tutar,
        "sermaye_para_birimi": "TRY" if tutar is not None else "",
        "iflas_konkordato": "; ".join(BAYRAK[b] for b in bayraklar if b in ("iflas", "konkordato")),
        "kayit_turu": "SIRKET",
        "serhler": [{"sira": i + 1, "tur": SERH_TUR.get(b, "DIGER"),
                     "aciklama": f"KYB Radar süren risk bayrağı: {BAYRAK.get(b, b.upper())}",
                     "karar_tarihi": None, "muhlet_bitis": None, "mahkeme": "", "durum": "SURUYOR"}
                    for i, b in enumerate(bayraklar)],
    }


def adaylar(session: Session, *, azami: int, party_ids: list[str] | None = None, yenile_gun: int | None = None) -> list[dict]:
    """Geçerli VKN'li aktif tüzel kişiler; hiç sicil kaydı olmayanlar (yenile_gun verilirse
    o günden eski KYB araması olanlar da). Başka kaynaktan sicili olan kart atlanır."""
    kosul = "NOT EXISTS (SELECT 1 FROM party_sicil s WHERE s.party_id = p.id)"
    if yenile_gun is not None:
        kosul = (f"NOT EXISTS (SELECT 1 FROM party_sicil s WHERE s.party_id = p.id AND (s.kaynak <> '{KAYNAK}' "
                 f"OR s.sorgu_zamani > now() - make_interval(days => {int(yenile_gun)})))")
    ek = "AND p.id = ANY(:ids)" if party_ids else ""
    satirlar = session.execute(
        text(
            f"""
            SELECT DISTINCT ON (p.id) p.id, i.id_value AS vkn, p.code FROM party p
            JOIN party_identifier i ON i.party_id = p.id AND i.id_type = 'VKN' AND i.active
            WHERE p.party_type = 'TUZEL' AND p.status = 'AKTIF' AND {kosul} {ek}
            ORDER BY p.id, i.id_value
            """
        ),
        {"ids": party_ids or []},
    ).mappings().all()
    secili = sorted((dict(r) for r in satirlar if vkn_gecerli(r["vkn"])), key=lambda r: (r["code"] or "", r["id"]))
    return secili[:azami]


def tara(session: Session, principal: Principal, now: datetime, *, azami: int = 100, party_ids: list[str] | None = None,
         yenile_gun: int | None = None, kuru: bool = False, ayar: KybAyar | None = None, tasima: Any = None,
         uyu: Callable[[float], None] = time.sleep, ilerleme: Callable[[dict], None] | None = None) -> dict:
    """Toplu arama. Her kart ayrı işlemde yazılır (kesilirse kaldığı yerden sürer).
    kuru: aday sayısını verir, istek atmaz, yazmaz."""
    from mdorm.sicil import kaydet

    ayar = ayar or ayar_oku()
    liste = adaylar(session, azami=azami, party_ids=party_ids, yenile_gun=yenile_gun)
    if kuru:
        return {"durum": "KURU", "kaynak": KAYNAK, "aday": len(liste), "etkin": ayar.etkin, "anahtar": ayar.hazir()}
    if not ayar.etkin:
        return {"durum": "KAPALI", "kaynak": KAYNAK, "aday": len(liste)}
    if not ayar.hazir():
        return {"durum": "ANAHTAR_YOK", "kaynak": KAYNAK, "aday": len(liste)}
    t = tasima or HttpTasima()
    sayac = {"aday": len(liste), "sorgulanan": 0, "kaydedilen": 0, "eslesen": 0, "bulunamadi": 0, "coklu_eslesme": 0,
             "bayrakli": 0, "kapali_durum": 0, "hata": 0}
    bant: dict[str, int] = {}
    neden = ""
    try:
        for i, aday in enumerate(liste):
            if i and ayar.aralik_sn:
                uyu(ayar.aralik_sn)
            y = ara(ayar, aday["vkn"], t, uyu=uyu)
            sayac["sorgulanan"] += 1
            if y["durum"] in ("ANAHTAR", "YETKI"):
                neden = y["durum"]
                sayac["hata"] += 1
                break
            if y["durum"] != "TAMAM":
                sayac["hata"] += 1
                continue
            sirket, adet = esles(y["govde"], aday["vkn"])
            alan = alan_uret(sirket)
            ham = {"kaynak": "fraud.com KYB Radar /v1/ara", "eslesen_sayisi": adet,
                   "toplam": y["govde"].get("total"), "sirket": sirket}
            try:
                kaydet(session, aday["id"], alan, kaynak=KAYNAK, kart=KART, evidence_id=None, ham=ham,
                       kaydeden=principal.sub, now=now)
                session.commit()
            except Exception as exc:  # tek kartın yazım hatası taramayı durdurmaz
                session.rollback()
                sayac["hata"] += 1
                sayac["yazim_hatasi"] = sayac.get("yazim_hatasi", 0) + 1
                sayac["son_hata"] = type(exc).__name__
                continue
            sayac["kaydedilen"] += 1
            if sirket is None:
                sayac["bulunamadi"] += 1
            else:
                sayac["eslesen"] += 1
                sayac["coklu_eslesme"] += int(adet > 1)
                sayac["bayrakli"] += int(bool(alan["serhler"]))
                sayac["kapali_durum"] += int(alan["durum"] not in ("AKTIF", ""))
                b = str((sirket.get("risk_score") or {}).get("band") or "yok")
                bant[b] = bant.get(b, 0) + 1
            if ilerleme and sayac["sorgulanan"] % 100 == 0:
                ilerleme({**sayac, "risk_bandi": dict(bant)})
    finally:
        if tasima is None:
            t.close()
    sonuc = {"durum": neden or "TAMAM", "kaynak": KAYNAK, **sayac, "risk_bandi": bant}
    append_audit(session, at=now, actor=principal.sub, position=principal.position_code, action="SICIL_SORGU",
                 object_ref="sicil:kyb", detail={k: str(v) for k, v in sonuc.items()})
    session.commit()
    return sonuc


# --- Ekran (0.1.178): KYB sonuçları listesi ve kart bilgisi --------------------------------

BANT_AD = {"kritik": "Kritik (60+)", "yuksek": "Yüksek (35–59)", "orta": "Orta (15–34)", "dusuk": "Düşük (1–14)",
           "gostergesiz": "Göstergesiz (0)"}
BANT_SIRA = ("kritik", "yuksek", "orta", "dusuk", "gostergesiz")
BAYRAK_AD = {"konkordato": "Konkordato", "iflas": "İflas", "kayyim": "Kayyım", "haciz": "Haciz", "tasfiye": "Tasfiye",
             "terkin": "Terkin", "mahkeme": "Mahkeme kararı"}
DURUM_AD = {"AKTIF": "Aktif", "TASFIYEDE": "Tasfiyede", "KAPANMIS": "Kapanmış", "NAKIL_SILINME": "Başka sicile nakil",
            "TUR_DEGISTIRDI": "Tür değiştirdi"}

_SON_KYB = f"""
    SELECT DISTINCT ON (s.party_id) s.party_id, s.id AS sicil_id, s.sorgu_zamani, s.mersis_no, s.unvan AS kyb_unvan,
           s.durum, s.il, s.bulunamadi, s.ham
    FROM party_sicil s WHERE s.kaynak = '{KAYNAK}'
    ORDER BY s.party_id, s.sorgu_zamani DESC, s.id DESC
"""


def _satir(r: dict) -> dict:
    sirket = (r.get("ham") or {}).get("sirket") or {}
    rs = sirket.get("risk_score") or {}
    return {
        "party_id": r["party_id"], "code": r["code"], "party_type": r["party_type"], "title_raw": r["title_raw"],
        "scope_sektor": r["scope_sektor"], "scope_firma": r["scope_firma"],
        "sorgu_zamani": r["sorgu_zamani"], "mersis_no": r["mersis_no"], "kyb_unvan": r["kyb_unvan"], "durum": r["durum"],
        "il": r["il"], "bulunamadi": r["bulunamadi"], "bant": str(rs.get("band") or ""), "skor": rs.get("score"),
        "bayraklar": [b for b in (sirket.get("active_risk_flags") or []) if isinstance(b, str)],
        "oneri": r.get("oneri"), "karar": r.get("karar"),
    }


def _tum(session: Session) -> list[dict]:
    rows = session.execute(text(f"""
        WITH k AS ({_SON_KYB})
        SELECT k.*, p.code, p.party_type, p.title_raw, p.scope_sektor, p.scope_firma,
               (SELECT r.seviye FROM party_risk r WHERE r.party_id = k.party_id AND r.tur = 'KURAL'
                ORDER BY r.zaman DESC, r.id DESC LIMIT 1) AS oneri,
               (SELECT r.seviye FROM party_risk r WHERE r.party_id = k.party_id AND r.tur = 'KARAR'
                  AND (r.gecerlilik_bitis IS NULL OR r.gecerlilik_bitis > CURRENT_DATE)
                ORDER BY r.zaman DESC, r.id DESC LIMIT 1) AS karar
        FROM k JOIN party p ON p.id = k.party_id
    """)).mappings().all()
    return [_satir(dict(r)) for r in rows]


def ekran(session: Session, principal: Principal, *, bant: str = "", bayrak: str = "", durum: str = "", oneri: str = "",
          q: str = "", sayfa: int = 1, sayfa_boyu: int = 100) -> dict:
    """Kapsama göre süzülmüş KYB sonuçları: özet sayılar + süzülmüş, sayfalı liste."""
    from mdorm.scope import scope_matches

    hepsi = [s for s in _tum(session) if scope_matches(principal, s["scope_sektor"], s["scope_firma"])]
    ozet = {"toplam": len(hepsi), "eslesen": sum(not s["bulunamadi"] for s in hepsi),
            "bulunamadi": sum(bool(s["bulunamadi"]) for s in hepsi),
            "bayrakli": sum(bool(s["bayraklar"]) for s in hepsi),
            "aktif_disi": sum((not s["bulunamadi"]) and not (s["durum"] or "").startswith("AKTIF") for s in hepsi),
            "bant": {b: sum(s["bant"] == b for s in hepsi) for b in BANT_SIRA},
            "bayrak": {b: sum(b in s["bayraklar"] for s in hepsi) for b in BAYRAK_AD},
            "oneri": {o: sum(s["oneri"] == o for s in hepsi) for o in ("YUKSEK", "ORTA", "DUSUK")},
            "karar_verilen": sum(s["karar"] is not None for s in hepsi),
            "son_sorgu": max((s["sorgu_zamani"] for s in hepsi), default=None)}
    sec = hepsi
    if bant:
        sec = [s for s in sec if s["bant"] == bant]
    if bayrak == "herhangi":
        sec = [s for s in sec if s["bayraklar"]]
    elif bayrak:
        sec = [s for s in sec if bayrak in s["bayraklar"]]
    if durum == "bulunamadi":
        sec = [s for s in sec if s["bulunamadi"]]
    elif durum == "aktif_disi":
        sec = [s for s in sec if not s["bulunamadi"] and not (s["durum"] or "").startswith("AKTIF")]
    elif durum == "aktif":
        sec = [s for s in sec if (s["durum"] or "").startswith("AKTIF")]
    if oneri:
        sec = [s for s in sec if s["oneri"] == oneri]
    if q:
        qq = q.strip().casefold()
        sec = [s for s in sec if qq in (s["code"] or "").casefold() or qq in (s["title_raw"] or "").casefold()
               or qq in (s["kyb_unvan"] or "").casefold() or qq in (s["mersis_no"] or "")]
    agirlik = {"YUKSEK": 0, "ORTA": 1, "DUSUK": 2}
    sec.sort(key=lambda s: (agirlik.get(s["oneri"] or "", 3), -(s["skor"] or 0), s["code"] or ""))
    sayfa = max(1, int(sayfa))
    bas = (sayfa - 1) * sayfa_boyu
    return {"ozet": ozet, "satirlar": sec[bas:bas + sayfa_boyu], "bulunan": len(sec), "sayfa": sayfa,
            "sayfa_sayisi": max(1, -(-len(sec) // sayfa_boyu))}


def kart_bilgisi(session: Session, party_id: str) -> dict | None:
    """İş ortağı sayfası için son KYB araması (risk skoru ve bandı dahil)."""
    r = session.execute(text(f"SELECT * FROM ({_SON_KYB}) k WHERE k.party_id = :p"), {"p": party_id}).mappings().one_or_none()
    if r is None:
        return None
    sirket = (r["ham"] or {}).get("sirket") or {}
    rs = sirket.get("risk_score") or {}
    return {"sorgu_zamani": r["sorgu_zamani"], "bulunamadi": r["bulunamadi"], "mersis_no": r["mersis_no"],
            "durum": r["durum"], "bant": str(rs.get("band") or ""), "skor": rs.get("score"),
            "bayraklar": [b for b in (sirket.get("active_risk_flags") or []) if isinstance(b, str)],
            "son_ilan": str(sirket.get("last_announcement_date") or "")[:10],
            "kaynak_tarih": str((sirket.get("status") or {}).get("date") or "")[:10]}
