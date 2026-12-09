"""Canlı kurulumun yerinde yükseltme planı. Sır taşımaz ve yazmaz.

Kapı, prova kanıtı ve sabit onay metni olmadan açılmaz. mdorm_dev ve 8741
bu planda yoktursa eski ret durur.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

ONAY_METNI = "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741"
LIVE_PORT = 8741
LIVE_DATABASE = "mdorm_dev"


def packaged_head() -> str:
    """Paket içindeki Alembic betiklerinin başı. Sabit revizyon yazılmaz.

    İçe aktarma anında çalışmaz. `py -3.12` başlangıç kapısı Alembic istemez.
    """
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    if not head:
        raise RuntimeError("Paket Alembic head okunamadı.")
    return head


def __getattr__(name: str):
    if name == "HEAD":
        return packaged_head()
    raise AttributeError(name)
_SHA = re.compile(r"^[0-9a-f]{64}$")
_COPY = re.compile(r"^mdorm_restore_[a-z0-9_]{1,24}$")
_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_BOS_KEYS = ("lokasyon_sayisi", "lokasyon_kodlari", "org_sayisi", "org_kodlari")


def _fail(kod: str, mesaj: str) -> dict:
    return {"uygun": False, "kod": kod, "mesaj": mesaj, "sir_yok": True}


def _norm(path: str) -> str:
    return str(path or "").replace("/", "\\").rstrip("\\").casefold()


def _when(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _kodlar(value, sayi_key: str, kod_key: str) -> tuple[bool, str]:
    if not isinstance(value, dict):
        return False, "Boş kapsam envanteri sayı ve kod listesidir."
    extra = set(value) - set(_BOS_KEYS)
    if extra:
        return False, "Envanter yalnız lokasyon ve organizasyon kodu taşır."
    try:
        count = int(value.get(sayi_key))
    except (TypeError, ValueError):
        return False, "Envanter sayısı tam sayı olmalıdır."
    codes = value.get(kod_key)
    if count < 0 or not isinstance(codes, list) or len(codes) != count:
        return False, "Envanter sayısı kod listesiyle aynı olmalıdır."
    seen: set[str] = set()
    for code in codes:
        text_code = str(code)
        if text_code in seen or not _CODE.fullmatch(text_code) or text_code.isdigit() and len(text_code) == 11:
            return False, "Envanter kodu kayıt kodudur. Kişi verisi yazılmaz."
        seen.add(text_code)
    return True, ""


def bos_kapsam_uygun(value) -> dict:
    """Prova envanteri. Kapsamı boş kalan lokasyon ve org kodları. Kişi verisi yoktur."""
    if not isinstance(value, dict):
        return _fail("ENVANTER", "Prova boş kapsam envanteri taşımıyor. Yerinde yükseltme yazılmadı.")
    for sayi_key, kod_key in (("lokasyon_sayisi", "lokasyon_kodlari"), ("org_sayisi", "org_kodlari")):
        ok, message = _kodlar(value, sayi_key, kod_key)
        if not ok:
            return _fail("ENVANTER", message + " Yerinde yükseltme yazılmadı.")
    return {
        "uygun": True,
        "lokasyon_sayisi": int(value["lokasyon_sayisi"]),
        "lokasyon_kodlari": [str(code) for code in value["lokasyon_kodlari"]],
        "org_sayisi": int(value["org_sayisi"]),
        "org_kodlari": [str(code) for code in value["org_kodlari"]],
    }


def prova_uygun(prova: dict, yedek_sha256: str, now: str) -> dict:
    """Son 24 saatteki yedeğin kopya provası. Sır alanı kabul edilmez."""
    if not isinstance(prova, dict):
        return _fail("PROVA", "Prova kanıtı yok. Yerinde yükseltme yazılmadı.")
    if any(key.lower().endswith("key") or "sifre" in key.lower() or "password" in key.lower() for key in prova):
        return _fail("SIR", "Prova sır taşıyamaz. Yerinde yükseltme yazılmadı.")
    digest = str(prova.get("yedek_sha256") or "")
    given = str(yedek_sha256 or "").lower()
    if not _SHA.fullmatch(digest) or digest != given:
        return _fail("OZET", "Yedek özeti prova ile aynı değil. Yerinde yükseltme yazılmadı.")
    if not _COPY.fullmatch(str(prova.get("veritabani") or "")):
        return _fail("KOPYA", "Prova yalnız mdorm_restore_ kopyasında geçerlidir.")
    beklenen_head = packaged_head()
    if prova.get("goc") is not True or str(prova.get("alembic") or "") != beklenen_head:
        return _fail("GOC", "Kopya provası head göçünü göstermiyor. Yerinde yükseltme yazılmadı.")
    paket = str(prova.get("paket_sha256") or "")
    if not _SHA.fullmatch(paket):
        return _fail("PAKET", "Prova paket özeti yok. Yerinde yükseltme yazılmadı.")
    if not str(prova.get("yedek_adi") or "").lower().endswith(".dump.aes"):
        return _fail("YEDEK", "Prova yedek dosya adını taşımıyor. Yerinde yükseltme yazılmadı.")
    taken = _when(str(prova.get("yedek_zamani") or ""))
    current = _when(str(now or ""))
    if taken is None or current is None:
        return _fail("ZAMAN", "Yedek zamanı saat dilimiyle yazılmalıdır.")
    age = current - taken
    if age < timedelta(0) or age > timedelta(hours=24):
        return _fail("ZAMAN", "Yedek son 24 saat içinde alınmış olmalıdır. Yerinde yükseltme yazılmadı.")
    inventory = bos_kapsam_uygun(prova.get("bos_kapsam"))
    if not inventory["uygun"]:
        return inventory
    return {
        "uygun": True,
        "kod": "PROVA",
        "mesaj": "Kopya provası ve yedek özeti tutuyor.",
        "sir_yok": True,
        "bos_kapsam": {
            "lokasyon_sayisi": inventory["lokasyon_sayisi"],
            "lokasyon_kodlari": inventory["lokasyon_kodlari"],
            "org_sayisi": inventory["org_sayisi"],
            "org_kodlari": inventory["org_kodlari"],
        },
    }


def yerinde_manifest_allows(manifest: dict | None, runtime_root: str) -> bool:
    """Başlatma ve durdurma kapısı. Prova dosyası yeniden okunmaz; manifesto yeter."""
    if not isinstance(manifest, dict):
        return False
    if manifest.get("yerinde_yukseltme") is not True:
        return False
    if manifest.get("yerinde_onay") != ONAY_METNI:
        return False
    if manifest.get("veritabani") != LIVE_DATABASE:
        return False
    try:
        port = int(manifest.get("port"))
    except (TypeError, ValueError):
        return False
    if port != LIVE_PORT:
        return False
    if _norm(str(manifest.get("kok") or "")) != _norm(runtime_root) or not _norm(runtime_root):
        return False
    return bool(_SHA.fullmatch(str(manifest.get("yerinde_prova_sha") or "")))


def yerinde_kaydi_uygun(manifest: dict | None, runtime_root: str) -> bool:
    """Yerinde kayıt. Canlı 8741 veya izole prova portu. 8741 izole kayıtta yok."""
    if yerinde_manifest_allows(manifest, runtime_root):
        return True
    if not isinstance(manifest, dict):
        return False
    if manifest.get("yerinde_yukseltme") is not True:
        return False
    if manifest.get("yerinde_onay") != ONAY_METNI:
        return False
    if manifest.get("veritabani") != LIVE_DATABASE:
        return False
    if _norm(str(manifest.get("kok") or "")) != _norm(runtime_root) or not _norm(runtime_root):
        return False
    if not _SHA.fullmatch(str(manifest.get("yerinde_prova_sha") or "")):
        return False
    return uygulama_portu(manifest, canli=False).get("uygun") is True


def plan_yerinde_upgrade(facts: dict) -> dict:
    """Yazmadan önce karar. Sır kopyalanmaz."""
    if str(facts.get("onay_metni") or "") != ONAY_METNI:
        return _fail("ONAY", "Onay metni sabit cümle değil. Yerinde yükseltme yazılmadı.")
    manifest = facts.get("manifest") or {}
    runtime = str(facts.get("runtime_root") or "")
    if not isinstance(manifest, dict) or manifest.get("urun") != "mdorm" or manifest.get("ortam") != "DEV":
        return _fail("MANIFEST", "Kurulum manifestosu MDORM DEV kaydı değil. Yerinde yükseltme yazılmadı.")
    if _norm(str(manifest.get("kok") or "")) != _norm(runtime):
        return _fail("KOK", "Manifest kökü ile runtime aynı değil. Yerinde yükseltme yazılmadı.")
    recorded_port = manifest.get("port")
    if recorded_port is not None:
        try:
            int(recorded_port)
        except (TypeError, ValueError):
            return _fail("PORT", "Manifest portu sayı değil. Yerinde yükseltme yazılmadı.")
    if str(facts.get("env_database") or "") != LIVE_DATABASE:
        return _fail("HEDEF", "Kurulum sırının veritabanı mdorm_dev değil. Yerinde yükseltme yazılmadı.")
    recorded = manifest.get("veritabani")
    if recorded is not None and recorded != LIVE_DATABASE:
        return _fail("HEDEF", "Manifest veritabanı mdorm_dev değil. Yerinde yükseltme yazılmadı.")
    backup = str(facts.get("yedek_yol") or "").replace("/", "\\")
    root = runtime.replace("/", "\\").rstrip("\\") + "\\backup\\"
    if not backup or not _norm(backup).startswith(_norm(root)):
        return _fail("YEDEK", "Yedek kurulumun backup klasöründe değil. Yerinde yükseltme yazılmadı.")
    if not str(backup).lower().endswith(".dump.aes"):
        return _fail("YEDEK", "Yedek şifreli .dump.aes olmalıdır. Düz yedek kabul edilmez.")
    proof = prova_uygun(facts.get("prova") or {}, str(facts.get("yedek_sha256") or ""), str(facts.get("now") or ""))
    if not proof["uygun"]:
        return proof
    verilen_paket = str(facts.get("paket_sha256") or "").lower()
    if verilen_paket and verilen_paket != str((facts.get("prova") or {}).get("paket_sha256") or "").lower():
        return _fail("PAKET", "Prova paket özeti bu paketle aynı değil. Yerinde yükseltme yazılmadı.")
    if "canli" not in facts:
        return _fail("MOD", "Canlı yükseltme modu açık değil. Varsayılan 8741 seçilmedi.")
    karar = uygulama_portu(manifest if isinstance(manifest, dict) else None, canli=bool(facts.get("canli")), pg_port=facts.get("pg_port"))
    if not karar["uygun"]:
        return karar
    hedef = karar["port"]
    return {
        "uygun": True,
        "kod": "YERINDE",
        "mesaj": "Yerinde yükseltme yalnız bu kurulumda, aynı port ve aynı sır dosyasıyla planlandı.",
        "sir_yok": True,
        "port": hedef,
        "veritabani": LIVE_DATABASE,
        "adimlar": ["durdur", "port_kontrol", "kaplama", "goc", "yetki", "baslat", "saglik"],
        "port_notu": f"Canlı süreç resmi durdurma yoluyla kapanır. {hedef} ondan sonra kontrol edilir. Yabancı süreç sonlandırılmaz.",
        "geri_al": ["durdur", "manifest", "kaplama", "veritabani"],
        "bos_kapsam": proof["bos_kapsam"],
    }


ONCEKI_SURUM = "0.1.3.dev0"
LEGACY_SURUMLER = frozenset({"0.1.1.dev0", "0.1.3.dev0"})
_SURUM = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:\.dev\d+)?$")
_FAZ_GERI = frozenset({"kaplama", "goc", "baslat", "saglik"})


def plan_bolunme(facts: dict) -> dict:
    """Bölünmüş kesim: kod 0.1.3, şema 0026, manifesto yerinde, API yok.

    Geri: 0003 yedeği ve 0.1.3 başlar. Tamamla: yeni kaplama, sanal ortam ve yeni sürüm.
    """
    manifest = facts.get("manifest") if isinstance(facts.get("manifest"), dict) else {}
    if manifest.get("urun") != "mdorm":
        return _fail("BOLUNME", "Manifest MDORM kaydı değil. Bölünmüş kurtarma yazılmadı.")
    if manifest.get("yerinde_yukseltme") is not True:
        return _fail("BOLUNME", "Yerinde yükseltme bayrağı yok. Bölünmüş kurtarma yazılmadı.")
    mode = str(facts.get("mod") or "")
    updated = dict(manifest)
    if mode == "geri":
        updated["surum"] = ONCEKI_SURUM
        updated["yerinde_yukseltme"] = False
        updated.pop("yerinde_onay", None)
        updated["veritabani"] = LIVE_DATABASE
        updated["port"] = LIVE_PORT
        return {
            "uygun": True,
            "kod": "GERI",
            "mesaj": "0003 yedeği geri alınır ve 0.1.3 başlar. Yeni şema kalmaz.",
            "manifest": updated,
            "baslat": "onceki",
        }
    if mode == "tamamla":
        surum = str(facts.get("paket_surum") or "")
        if not surum or surum == ONCEKI_SURUM:
            return _fail("BOLUNME", "Tamamlama paket sürümü yok. Yazılmadı.")
        updated["surum"] = surum
        updated["yerinde_yukseltme"] = True
        updated["yerinde_onay"] = ONAY_METNI
        updated["veritabani"] = LIVE_DATABASE
        updated["port"] = LIVE_PORT
        return {
            "uygun": True,
            "kod": "TAMAMLA",
            "mesaj": "Kaplama ve sanal ortam tamamlanır. Şema 0026 kalır. Yeni sürüm başlar.",
            "manifest": updated,
            "baslat": "yeni",
        }
    return _fail("BOLUNME", "Kurtarma modu Geri veya Tamamla olmalıdır.")


def _surum_parcasi(surum: str) -> tuple[int, int, int] | None:
    match = _SURUM.fullmatch(surum.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def onceki_surum_kabul(surum: str) -> bool:
    """0.1.1 ve 0.1.3 eski kapıdadır. 0.1.4 ve sonrası geri alınan kurulum olarak açılır."""
    if surum in LEGACY_SURUMLER:
        return True
    parsed = _surum_parcasi(surum)
    return parsed is not None and parsed >= (0, 1, 4)


def plan_onceki_canli(facts: dict) -> dict:
    """Geri alınan kurulumun resmi 8741 kapısı. 0.1.4 ve sonrası kendi sürümüyle açılır."""
    manifest = facts.get("manifest") if isinstance(facts.get("manifest"), dict) else {}
    runtime = str(facts.get("runtime_root") or "")
    surum = str(manifest.get("surum") or "")
    if manifest.get("urun") != "mdorm" or not onceki_surum_kabul(surum):
        return _fail("ONCEKI", "Önceki canlı manifestosu 0.1.1, 0.1.3 veya 0.1.4+ değil. Başlatılmadı.")
    yeni_kusak = surum not in LEGACY_SURUMLER
    if manifest.get("yerinde_yukseltme") is True and not yeni_kusak:
        return _fail("ONCEKI", "Yerinde yükseltme manifestosu 0.1.3 başlatması değildir.")
    if _norm(str(manifest.get("kok") or "")) != _norm(runtime) or not _norm(runtime):
        return _fail("KOK", "Önceki canlı kökü runtime ile aynı değil. Başlatılmadı.")
    try:
        port = int(manifest.get("port"))
    except (TypeError, ValueError):
        return _fail("PORT", "Önceki canlı portu 8741 değil. Başlatılmadı.")
    if port != LIVE_PORT:
        return _fail("PORT", "Önceki canlı portu 8741 değil. Başlatılmadı.")
    recorded = manifest.get("veritabani")
    if recorded not in (None, "", LIVE_DATABASE):
        return _fail("HEDEF", "Önceki canlı veritabanı mdorm_dev değil. Başlatılmadı.")
    acilan = surum if yeni_kusak else ONCEKI_SURUM
    mesaj = "0.1.3 resmi başlatma kapısı açıldı." if not yeni_kusak else "Önceki kurulum kendi sürümüyle açılır."
    return {
        "uygun": True,
        "kod": "ONCEKI",
        "mesaj": mesaj,
        "surum": acilan,
        "port": LIVE_PORT,
        "veritabani": LIVE_DATABASE,
        "sir_yok": True,
    }


def yukselt_cikis_kodu(faz: str, geri_sonuc: str = "", eski_ayakta: bool = False) -> dict:
    """0 yalnız gerçek başarı içindir. Bu fonksiyon başarısızlık kodunu döner.

    2: geri alındı ve eski sürüm ayakta. 3: geri alma da başarısız.
    1: yükseltme geri alma fazına gelmeden durdu.
    """
    phase = str(faz or "")
    if phase in _FAZ_GERI or phase == "onkontrol":
        if str(geri_sonuc or "") == "ESIT" and eski_ayakta:
            return {"uygun": True, "cikis": 2, "mesaj": "Geri alma ESIT. Eski sürüm ayakta. Çıkış 2."}
        if phase in _FAZ_GERI or str(geri_sonuc or "") in {"KALDI", "HATA", "GERI_YOK"}:
            return {"uygun": True, "cikis": 3, "mesaj": "Geri alma başarısız. Çıkış 3."}
        if phase == "onkontrol" and eski_ayakta:
            return {"uygun": True, "cikis": 2, "mesaj": "Geri alma ESIT. Eski sürüm ayakta. Çıkış 2."}
        return {"uygun": True, "cikis": 3, "mesaj": "Geri alma başarısız. Çıkış 3."}
    return {"uygun": True, "cikis": 1, "mesaj": "Yükseltme tamamlanmadı. Geri alma yok. Çıkış 1."}


def karar_yukselt_hata(faz: str, port_dolu: bool, geri_sonuc: str = "") -> dict:
    """Geri alma yalnız kaplama veya göç başladıktan sonra. Öncesinde canlı sürüme dokunulmaz."""
    phase = str(faz or "")
    dolu = bool(port_dolu)
    if phase == "hazir":
        if dolu:
            return {
                "uygun": True,
                "kod": "DOKUNMA",
                "geri_al": False,
                "baslat": False,
                "kurtar": False,
                "mesaj": "Geri alma yok. Canlı 0.1.3 çalışıyor.",
            }
        return {
            "uygun": True,
            "kod": "YENIDEN",
            "geri_al": False,
            "baslat": True,
            "kurtar": False,
            "surum": ONCEKI_SURUM,
            "mesaj": "Geri alma yok. Durdurulan 0.1.3 resmi başlatma yoluyla 8741'de açılır.",
        }
    if phase == "port":
        return {
            "uygun": True,
            "kod": "PORT",
            "geri_al": False,
            "baslat": False,
            "kurtar": False,
            "mesaj": "Geri alma yok. Port 8741 dolu. Yabancı süreç sonlandırılmadı. 0.1.3 başlatılmadı.",
        }
    if phase == "onkontrol":
        return {
            "uygun": True,
            "kod": "ONKONTROL",
            "geri_al": False,
            "baslat": True,
            "kurtar": False,
            "surum": ONCEKI_SURUM,
            "mesaj": "Yeni sürüm açılmadı. Göç yok. Veritabanı değişmedi. 0.1.3 yeniden başlar.",
        }
    if phase in _FAZ_GERI:
        sonuc = str(geri_sonuc or "")
        if sonuc == "ESIT":
            return {
                "uygun": True,
                "kod": "ESIT",
                "geri_al": True,
                "baslat": True,
                "kurtar": False,
                "surum": ONCEKI_SURUM,
                "mesaj": "Geri alma eşit. 0.1.3 resmi başlatma yoluyla 8741'de açılır.",
            }
        if sonuc == "KALDI":
            return {
                "uygun": True,
                "kod": "KALDI",
                "geri_al": True,
                "baslat": False,
                "kurtar": True,
                "mesaj": "KALDI. Hiçbir süreç başlatılmadı. GeriAl-Yerinde.ps1 -Kurtar ile yarım ad eski adına döner.",
            }
        return {
            "uygun": True,
            "kod": "GERI_YOK",
            "geri_al": True,
            "baslat": False,
            "kurtar": True,
            "mesaj": "Geri alma tamamlanmadı. Hiçbir süreç başlatılmadı. GeriAl-Yerinde.ps1 -Kurtar adımı kontrol edilir.",
        }
    return {
        "uygun": False,
        "kod": "FAZ",
        "geri_al": False,
        "baslat": False,
        "kurtar": False,
        "mesaj": "Bilinmeyen yükseltme fazı. Yazılmadı.",
        "sir_yok": True,
    }


def plan_yerinde_goc(facts: dict) -> dict:
    """Goc -Mod yerinde kapısı. Prova yoksa canlıya yazılmaz."""
    if str(facts.get("onay_metni") or "") != ONAY_METNI or facts.get("onay_yerinde") is not True:
        return _fail("ONAY", "Yerinde göç sabit onay metni ister. Yazılmadı.")
    if str(facts.get("database") or "") != LIVE_DATABASE:
        return _fail("HEDEF", "Yerinde göç yalnız mdorm_dev içindir. Başka ad yazılmaz.")
    proof = prova_uygun(facts.get("prova") or {}, str(facts.get("yedek_sha256") or ""), str(facts.get("now") or ""))
    if not proof["uygun"]:
        return proof
    return {"uygun": True, "kod": "YERINDE", "mesaj": "Yerinde göç prova kanıtıyla açıldı.", "sir_yok": True}


def next_manifest(old: dict, prova_sha: str) -> dict:
    """Başarılı sağlık kontrolünden önce yazılacak manifesto. Eski alanlar durur."""
    if not isinstance(old, dict):
        raise ValueError("manifest")
    updated = dict(old)
    updated["veritabani"] = LIVE_DATABASE
    try:
        updated["port"] = int(updated.get("port"))
    except (TypeError, ValueError) as exc:
        raise ValueError("manifest port") from exc
    if updated["port"] < 1 or updated["port"] > 65535:
        raise ValueError("manifest port")
    updated["yerinde_yukseltme"] = True
    updated["yerinde_onay"] = ONAY_METNI
    updated["yerinde_prova_sha"] = str(prova_sha)
    return updated


def uygulama_portu(manifest: dict | None, *, canli: bool = False, pg_port: int | None = None) -> dict:
    """Fail-closed. 8741 yalnız açık canlı yükseltmede. İzole prova 8741'i reddeder."""
    named = {80, 443, 8000, 8800, 55432}
    try:
        if pg_port is not None and not isinstance(pg_port, bool):
            named.add(int(pg_port))
    except (TypeError, ValueError):
        return {"uygun": False, "kod": "PORT", "mesaj": "PostgreSQL portu geçersiz. Uygulama portu seçilmedi.", "sir_yok": True}
    if not isinstance(manifest, dict) or manifest.get("port") is None or manifest.get("port") == "":
        if canli:
            return {
                "uygun": True,
                "kod": "KAYIT",
                "port": LIVE_PORT,
                "mesaj": "Canlı manifesto portu yok. 8741 bir kez açıkça kaydedilir. Sessiz varsayılan yok.",
                "kayit": True,
                "sir_yok": True,
            }
        return {"uygun": False, "kod": "PORT", "mesaj": "İzole prova manifesto portu yok. 8741 seçilmedi.", "sir_yok": True}
    raw = manifest.get("port")
    if isinstance(raw, bool):
        return {"uygun": False, "kod": "PORT", "mesaj": "Manifesto portu geçersiz. Sessiz 8741 yok.", "sir_yok": True}
    try:
        port = int(raw)
    except (TypeError, ValueError):
        return {"uygun": False, "kod": "PORT", "mesaj": "Manifesto portu geçersiz. Sessiz 8741 yok.", "sir_yok": True}
    if port < 1 or port > 65535:
        return {"uygun": False, "kod": "PORT", "mesaj": "Manifesto portu geçersiz. Sessiz 8741 yok.", "sir_yok": True}
    if port in named or (pg_port is not None and port == int(pg_port)):
        return {
            "uygun": False,
            "kod": "PORT",
            "mesaj": "8000, 55432, PostgreSQL portu veya ayrılmış port uygulama portu olamaz. Sessiz 8741 yok.",
            "sir_yok": True,
        }
    if port == LIVE_PORT:
        if canli:
            return {"uygun": True, "kod": "CANLI", "port": LIVE_PORT, "mesaj": "Canlı yükseltme 8741.", "sir_yok": True}
        return {"uygun": False, "kod": "PORT", "mesaj": "İzole prova 8741 kullanamaz. Canlı port seçilmedi.", "sir_yok": True}
    if canli:
        return {"uygun": False, "kod": "PORT", "mesaj": "Canlı yükseltme yalnız 8741. Manifesto portu kullanılmadı.", "sir_yok": True}
    return {"uygun": True, "kod": "PROVA", "port": port, "mesaj": "İzole prova manifesto portunu kullanır.", "sir_yok": True}


def yaz_prova_envanter(path, envanter: dict) -> dict:
    """Prova JSON dosyasına yalnız bos_kapsam ekler. Diğer alanlar durur."""
    from pathlib import Path
    import json

    checked = bos_kapsam_uygun(_envanter_govdesi(envanter))
    if not checked["uygun"]:
        return checked
    target = Path(path)
    body: dict = {}
    if target.is_file():
        loaded = json.loads(target.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded, dict):
            return _fail("ENVANTER", "Prova dosyası nesne değil. Envanter yazılmadı.")
        body = loaded
    body["bos_kapsam"] = {
        "lokasyon_sayisi": checked["lokasyon_sayisi"],
        "lokasyon_kodlari": checked["lokasyon_kodlari"],
        "org_sayisi": checked["org_sayisi"],
        "org_kodlari": checked["org_kodlari"],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"uygun": True, "kod": "ENVANTER", "yol": str(target), "bos_kapsam": body["bos_kapsam"], "sir_yok": True}


def _kod_listesi(value) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _sayi(value, fallback: int) -> int:
    if value is None or value == "":
        return fallback
    return int(value)


def _envanter_govdesi(value: dict) -> dict:
    """Boş kod listesi geçerli sonuçtur: sayı 0 ve kodlar []."""
    lokasyon = _kod_listesi(value.get("lokasyon_kodlari"))
    org = _kod_listesi(value.get("org_kodlari"))
    return {
        "lokasyon_sayisi": _sayi(value.get("lokasyon_sayisi"), len(lokasyon)),
        "lokasyon_kodlari": lokasyon,
        "org_sayisi": _sayi(value.get("org_sayisi"), len(org)),
        "org_kodlari": org,
    }


def plan_yerinde_restore(database: str, onay_metni: str) -> dict:
    """Başarısızlıkta canlı veritabanına dönüş. Normal geri yükleme kapısı durur."""
    if onay_metni != ONAY_METNI:
        return {"uygun": False, "kod": "ONAY", "mesaj": "Yerinde geri alma onay metni olmadan canlıya yazılmaz."}
    if database != LIVE_DATABASE:
        return {"uygun": False, "kod": "HEDEF", "mesaj": "Yerinde geri alma yalnız mdorm_dev üzerinedir."}
    return {"uygun": True, "kod": "GERI", "mesaj": "Yerinde geri alma yalnız başarısız yükseltmenin yedeğine yazılır.", "sir_yok": True}


def paket_ozeti(root=None) -> str:
    """Paketin kaplama özetinin SHA-256 değeri. Prova bu özete bağlanır."""
    import hashlib
    from pathlib import Path

    from mdorm import __version__

    base = Path(root) if root else Path(__file__).resolve().parents[1]
    pin = base / "deploy" / "windows" / f"overlay-{__version__}.sha256"
    if not pin.is_file():
        return ""
    return hashlib.sha256(pin.read_bytes()).hexdigest()


def kaydet_dogrulanmis_prova(
    path,
    *,
    yedek_sha256: str,
    yedek_adi: str,
    yedek_zamani: str,
    veritabani: str,
    klon_alembic: str,
    bos_kapsam: dict | None,
    now: str,
) -> dict:
    """Prova yalnız klon hedef head'e vardıysa yazılır."""
    from pathlib import Path
    import json

    beklenen = packaged_head()
    if str(klon_alembic or "") != beklenen:
        return _fail("GOC", f"Klon {klon_alembic or 'yok'} paket head {beklenen} değil. Prova yazılmadı.")
    ozet = paket_ozeti()
    if not _SHA.fullmatch(ozet):
        return _fail("PAKET", "Paket özeti okunamadı. Prova yazılmadı.")
    body = {
        "yedek_sha256": str(yedek_sha256 or "").lower(),
        "yedek_adi": yedek_adi,
        "yedek_zamani": yedek_zamani,
        "veritabani": veritabani,
        "alembic": beklenen,
        "paket_sha256": ozet,
        "goc": True,
        "bos_kapsam": bos_kapsam or {"lokasyon_sayisi": 0, "lokasyon_kodlari": [], "org_sayisi": 0, "org_kodlari": []},
    }
    karar = prova_uygun(body, body["yedek_sha256"], now)
    if not karar["uygun"]:
        return karar
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"uygun": True, "kod": "PROVA", "yol": str(target), "sir_yok": True, "alembic": beklenen, "paket_sha256": ozet}


def main(argv: list[str] | None = None) -> int:
    import sys

    from mdorm.machine_io import read_json_stdin, write_json

    command = (argv or sys.argv[1:])[:1]
    if not command or command[0] not in {"prova-yaz", "prova-tamamla", "prova-kaydet"}:
        write_json(_fail("KOMUT", "Prova yazma komutu yok."))
        return 2
    facts = read_json_stdin()
    if command[0] == "prova-tamamla":
        report = _fail("PROVA", "Tamamla kopya ve göç olmadan prova yazamaz.")
    elif command[0] == "prova-kaydet":
        report = kaydet_dogrulanmis_prova(
            str(facts.get("yol") or ""),
            yedek_sha256=str(facts.get("yedek_sha256") or ""),
            yedek_adi=str(facts.get("yedek_adi") or ""),
            yedek_zamani=str(facts.get("yedek_zamani") or ""),
            veritabani=str(facts.get("veritabani") or ""),
            klon_alembic=str(facts.get("klon_alembic") or ""),
            bos_kapsam=facts.get("bos_kapsam") if isinstance(facts.get("bos_kapsam"), dict) else None,
            now=str(facts.get("now") or ""),
        )
    else:
        envanter = facts.get("bos_kapsam") if isinstance(facts.get("bos_kapsam"), dict) else facts
        report = yaz_prova_envanter(str(facts.get("yol") or ""), envanter)
    write_json(report)
    return 0 if report.get("uygun") else 1


if __name__ == "__main__":
    import sys

    sys.exit(main())
