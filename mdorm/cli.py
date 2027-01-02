"""Komut satırı: denetim zinciri, ön kontrol, OpenAPI, izlenebilirlik."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def _utf8_stdio() -> None:
    """cp1252 konsol Türkçe hata metninde süreci düşürmesin."""
    for stream in (sys.stdout, sys.stderr):
        yeniden = getattr(stream, "reconfigure", None)
        if yeniden is None:
            continue
        try:
            yeniden(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()
    load_dotenv(Path("var/dev.env"))
    parser = argparse.ArgumentParser(prog="mdorm")
    sub = parser.add_subparsers(dest="komut", required=True)
    audit = sub.add_parser("audit")
    audit_sub = audit.add_subparsers(dest="islem", required=True)
    audit_sub.add_parser("verify")
    access = sub.add_parser("access")
    access_sub = access.add_subparsers(dest="islem", required=True)
    access_sub.add_parser("verify")
    certificate = sub.add_parser("certificate")
    certificate_sub = certificate.add_subparsers(dest="islem", required=True)
    certificate_sub.add_parser("verify")
    trace = sub.add_parser("trace")
    trace_sub = trace.add_subparsers(dest="islem", required=True)
    trace_sub.add_parser("verify")
    pre = sub.add_parser("preflight")
    pre.add_argument("--port", type=int, required=True)
    pre.add_argument("--path", action="append", default=[])
    openapi = sub.add_parser("openapi")
    openapi.add_argument("--output", default="openapi/openapi.yaml")
    sub.add_parser("traceability")
    outbox = sub.add_parser("outbox")
    outbox_sub = outbox.add_subparsers(dest="islem", required=True)
    publish = outbox_sub.add_parser("publish")
    publish.add_argument("--broker", choices=["sim"], required=True)
    jobs = sub.add_parser("jobs")
    jobs_sub = jobs.add_subparsers(dest="islem", required=True)
    jobs_sub.add_parser("daily")
    night = jobs_sub.add_parser("night")
    night.add_argument("--window-minutes", type=int)
    load = sub.add_parser("load")
    load.add_argument("--url", required=True)
    load.add_argument("--seconds", type=float, default=60)
    load.add_argument("--concurrency", type=int, default=8)
    load.add_argument("--warmup", type=float, default=2)
    golden = sub.add_parser("golden")
    golden.add_argument("--url", required=True)
    golden.add_argument("--dataset", default="lab/sentetik-fatura.json")
    fuzzy = sub.add_parser("fuzzy")
    fuzzy.add_argument("--url", required=True)
    fuzzy.add_argument("--esik", type=float, required=True)
    fuzzy.add_argument("--repeats", type=int, default=10)
    fuzzy.add_argument("--seed", type=int, default=0)
    serve = sub.add_parser("serve")
    ilk = sub.add_parser("ilk-yonetici")
    ilk.add_argument("--kullanici", required=True)
    ilk.add_argument("--dosya", required=True)
    ilk.add_argument("--kurtarma", action="store_true")
    ekle = sub.add_parser("kullanici-ekle")
    ekle.add_argument("--kullanici", required=True)
    ekle.add_argument("--rol", required=True)
    ekle.add_argument("--sektor", required=True)
    ekle.add_argument("--firma", required=True)
    ekle.add_argument("--dosya", required=True)
    sertifika = sub.add_parser("sertifika")
    sertifika.add_argument("--sunucu", required=True)
    sertifika.add_argument("--ip", required=True)
    sertifika.add_argument("--profil", required=True)
    sertifika.add_argument("--fqdn", default="")
    sertifika.add_argument("--dns", action="append", default=[])
    sertifika.add_argument("--ip-ek", action="append", default=[], dest="ip_ek")
    pfx = sub.add_parser("pfx-ayikla")
    pfx.add_argument("--pfx", required=True)
    pfx.add_argument("--profil", required=True)
    ag = sub.add_parser("ag-plan")
    aday = sub.add_parser("altin-aday")
    aday_sub = aday.add_subparsers(dest="islem", required=True)
    ice = aday_sub.add_parser("ice-aktar")
    ice.add_argument("--dosya")
    ice.add_argument("--stdin", action="store_true")
    ice.add_argument("--dosya-ozet", default="")
    ice.add_argument("--satir-sayisi", default="")
    disari = aday_sub.add_parser("disa-aktar")
    disari.add_argument("--cikti", required=True)
    disari.add_argument("--anahtar-dosyasi", required=True)
    aktarim = sub.add_parser("aktarim")
    aktarim_sub = aktarim.add_subparsers(dest="islem", required=True)
    ak_yukle = aktarim_sub.add_parser("yukle")
    ak_yukle.add_argument("--dosya", required=True)
    ak_yukle.add_argument("--kaynak", required=True)
    ak_yukle.add_argument("--firma", default="")
    ak_yukle.add_argument("--fark", action="store_true", help="Yalnız yeni ve değişen satırları yazar; aynı satırlar ve yapılmış temizlik korunur")
    ak_yukle.add_argument("--sektor", default="")
    ak_kod = aktarim_sub.add_parser("yukle-kod")
    ak_kod.add_argument("--dosya", required=True)
    ak_kod.add_argument("--kaynak", required=True)
    ak_kod.add_argument("--veri-seti", required=True, choices=["masraf_merkezi", "ozel_kod"])
    ak_kod.add_argument("--firma", default="")
    ak_kod.add_argument("--fark", action="store_true", help="Yalnız yeni ve değişen satırları yazar; aynı satırlar ve yapılmış temizlik korunur")
    ak_kod.add_argument("--sektor-yer", action="store_true")
    ak_uretim = aktarim_sub.add_parser("yukle-uretim")
    ak_uretim.add_argument("--dosya", required=True)
    ak_uretim.add_argument("--kaynak", required=True)
    ak_uretim.add_argument("--veri-seti", required=True, choices=["malzeme", "urun_agaci", "urun_agaci_satir", "rota", "rota_satir", "is_istasyonu", "sabit_kiymet"])
    ak_uretim.add_argument("--firma", default="")
    ak_uretim.add_argument("--fark", action="store_true", help="Yalnız yeni ve değişen satırları yazar; aynı satırlar ve yapılmış temizlik korunur")
    ak_finans = aktarim_sub.add_parser("yukle-finans")
    ak_finans.add_argument("--dosya", required=True)
    ak_finans.add_argument("--kaynak", required=True)
    ak_finans.add_argument("--veri-seti", required=True, choices=["banka", "banka_hesabi", "kasa", "cek_senet", "teminat"])
    ak_finans.add_argument("--firma", default="")
    ak_finans.add_argument("--fark", action="store_true", help="Yalnız yeni ve değişen satırları yazar; aynı satırlar ve yapılmış temizlik korunur")
    ak_say = aktarim_sub.add_parser("uretim-terfi-say", help="Asıl kayda geçişi sayar, yazmaz; geçiş ekrandan yapılır")
    ak_say.add_argument("--firma", required=True)
    ak_say.add_argument("--sektor", default="")
    ak_onar = aktarim_sub.add_parser("kapsam-onar")
    ak_onar.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    ak_ozet = aktarim_sub.add_parser("ozet")
    ak_ozet.add_argument("--parti", required=True)
    sicil = sub.add_parser("sicil")
    sicil_sub = sicil.add_subparsers(dest="islem", required=True)
    si_sorgu = sicil_sub.add_parser("sorgula")
    si_sorgu.add_argument("--kart", default="KART04", choices=["KART01", "KART02", "KART03", "KART04"])
    si_sorgu.add_argument("--azami", type=int, default=10)
    si_sorgu.add_argument("--party-id", action="append", default=[])
    si_sorgu.add_argument("--yenile-gun", type=int, default=None)
    si_sorgu.add_argument("--bekle", type=float, default=None)
    si_sorgu.add_argument("--kaynak", default=None, choices=["TOBB", "APIVOM"])
    si_kyb = sicil_sub.add_parser("kyb-tara", help="fraud.com KYB Radar ücretsiz araması; sicil önerisi yazar, kontör harcamaz")
    si_kyb.add_argument("--azami", type=int, default=100)
    si_kyb.add_argument("--party-id", action="append", default=[])
    si_kyb.add_argument("--yenile-gun", type=int, default=None)
    si_kyb.add_argument("--kuru", action="store_true", help="Yalnız aday sayısını verir; istek atmaz, yazmaz")
    si_kyb.add_argument("--risk", action="store_true", help="Bitince taranan kartlarda risk kurallarını çalıştırır (öneri)")
    si_kr = sicil_sub.add_parser("kyb-rapor-yukle", help="Sunucuda saklanan fraud.com KYB tam rapor dosyalarını sicil kaydı olarak yazar; istek atmaz, kontör harcamaz")
    si_kr.add_argument("--party-id", required=True)
    si_kr.add_argument("--klasor", required=True, help="ara.json, sirket.json, ubo.json, ag.json bulunan klasör")
    si_kr.add_argument("--kuru", action="store_true", help="Yazmadan ne yazılacağını gösterir")
    si_kr.add_argument("--risk", action="store_true", help="Yazdıktan sonra bu kartta risk kurallarını çalıştırır (öneri)")
    si_tr = sicil_sub.add_parser("turet", help="Kontörsüz: unvandan şirket türü, kapanmış şirkette terkin tarihi (yeni TURETIM satırı); istek atmaz")
    si_tr.add_argument("--kuru", action="store_true", help="Yazmadan kaç kartın dolacağını gösterir")
    si_tr.add_argument("--party-id", action="append", default=None)
    si_ad = sicil_sub.add_parser("kyb-aday-yukle", help="Unvanla bulunup MERSİS ile doğrulanan KYB adaylarını (JSONL) ADAY olarak yazar; onay ekrandan; istek atmaz")
    si_ad.add_argument("--dosya", required=True)
    si_ad.add_argument("--kuru", action="store_true")
    sicil_sub.add_parser("ozet")
    sicil_sub.add_parser("ayar")
    sicil_sub.add_parser("bakiye")
    dd = sub.add_parser("dis-dogrula", help="Yabancı iş ortağı: ülke sicili ve KDV servislerine numara sorgusu (sonuç öneridir, kart değişmez)")
    dd_sub = dd.add_subparsers(dest="islem", required=True)
    dd_sub.add_parser("kaynaklar", help="Bağlı kaynaklar ve hazır olup olmadıkları")
    dd_tara = dd_sub.add_parser("tara", help="Listedeki (ya da MD-DORM'daki yabancı vergi numaralı) kartları sorgular")
    dd_tara.add_argument("--dosya", default=None, help="CSV ya da xlsx: firma, kart_kodu, unvan, ulke, numara [, numara_turu]")
    dd_tara.add_argument("--kayitli", action="store_true", help="MD-DORM'da YABANCI_VERGI kimliği olan aktif kartları da ekler")
    dd_tara.add_argument("--yenile", action="store_true", help="Daha önce sorgulanmış tüm numaraları yeniden sorar (aylık kontrol)")
    dd_tara.add_argument("--kaynak", action="append", default=[], help="Yalnız bu kaynak(lar): VIES, ANAF, FR_RNE, ...")
    dd_tara.add_argument("--ulke", action="append", default=[], help="Yalnız bu ülke(ler), ISO kodu")
    dd_tara.add_argument("--yenile-gun", type=int, default=30, help="Bu kadar gün içinde sorulmuş numara yeniden sorulmaz (0: hep sor)")
    dd_tara.add_argument("--azami", type=int, default=1000)
    dd_tara.add_argument("--kuru", action="store_true", help="Yalnız planı sayar; istek atmaz, yazmaz")
    dd_av = dd_sub.add_parser("acik-veri", help="İndirilmiş ülke sicili dosyasında (CSV) listedeki numaraları arar; ağ kullanmaz")
    dd_av.add_argument("--ulke", required=True)
    dd_av.add_argument("--sicil-dosyasi", required=True)
    dd_av.add_argument("--dosya", default=None, help="Aranacak kart listesi (tara ile aynı biçim); verilmezse daha önce sorgulananlar")
    dd_av.add_argument("--no-sutun", required=True)
    dd_av.add_argument("--ad-sutun", default="")
    dd_av.add_argument("--adres-sutun", default="")
    dd_av.add_argument("--durum-sutun", default="")
    dd_av.add_argument("--faal-deger", action="append", default=[], help="Durum sütununda faal anlamına gelen değer(ler)")
    dd_av.add_argument("--ayrac", default="")
    dd_av.add_argument("--kodlama", default="utf-8-sig")
    dd_av.add_argument("--kaynak-adi", default="", help="Dosyanın resmî adı ve indirme tarihi (iz için)")
    dd_av.add_argument("--kuru", action="store_true")
    dd_sub.add_parser("ozet")
    risk_p = sub.add_parser("risk")
    risk_sub = risk_p.add_subparsers(dest="islem", required=True)
    ri_hesap = risk_sub.add_parser("hesapla")
    ri_hesap.add_argument("--azami", type=int, default=1000)
    ri_hesap.add_argument("--party-id", action="append", default=[])
    risk_sub.add_parser("ozet")
    alt_p = sub.add_parser("altin-isaret", help="Doğrulanmış ve eksiksiz müşteri kartına altın kayıt adayı önerisi (onay ekrandan)")
    alt_sub = alt_p.add_subparsers(dest="islem", required=True)
    al_oner = alt_sub.add_parser("oner", help="ALTIN-KAYIT-1 kuralını çalıştırır: ADAY / DUSTU yazar")
    al_oner.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    tur_p = sub.add_parser("tur-duzelt", help="Yalnız T.C. kimlik numarası taşıyan tüzel kartlar için TÜZEL → GERÇEK önerisi (onay ekrandan)")
    tur_sub = tur_p.add_subparsers(dest="islem", required=True)
    tu_oner = tur_sub.add_parser("oner", help="TUR-DUZELT-1 kuralını çalıştırır: ADAY yazar; kartı değiştirmez")
    tu_oner.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    kisi_p = sub.add_parser("kisi", help="Tekil kişi kartı ile kurum (yetkili/ortak) bağı")
    kisi_sub = kisi_p.add_subparsers(dest="islem", required=True)
    ki_oner = kisi_sub.add_parser("oner", help="Sicilden bağ önerisi üretir (onay ekrandan)")
    ki_oner.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    ki_den = kisi_sub.add_parser("yetki-denetle", help="Süresi dolan bağları PASIF yapar (günlük görev)")
    ki_den.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    grup_p = sub.add_parser("grup", help="Grup firma listesi (Vergi No + MERSİS/ticaret sicili Excel'i)")
    grup_sub = grup_p.add_subparsers(dest="islem", required=True)
    gr_yukle = grup_sub.add_parser("yukle-liste", help="Grup şirket önerisi + sicil/şube/yetkili kaydı; onay /grup-sirket ekranından")
    gr_yukle.add_argument("--dosya", required=True)
    gr_yukle.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    maliyet_p = sub.add_parser("maliyet", help="Maliyet tasarımı kataloğu (not 71: canlı maliyet, fiyatlama ağacı, R-MAL)")
    maliyet_sub = maliyet_p.add_subparsers(dest="islem", required=True)
    ml_tohum = maliyet_sub.add_parser("tohumla", help="Eksik katalog satırlarını taslak olarak ekler; var olana dokunmaz")
    ml_tohum.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    teknik_p = sub.add_parser("urun-teknik", help="Ürün teknik bilgisi (kimyasal kimlik, taşıma tehlikesi, spesifikasyon, belgeler)")
    teknik_sub = teknik_p.add_subparsers(dest="islem", required=True)
    ut_tohum = teknik_sub.add_parser("tohumla", help="Eksik satırları taslak olarak ekler; var olana dokunmaz")
    ut_tohum.add_argument("--kuru", action="store_true", help="Yalnız sayar, yazmaz")
    olcum_p = sub.add_parser("olcum")
    olcum_sub = olcum_p.add_subparsers(dest="islem", required=True)
    ol_esleme = olcum_sub.add_parser("esleme")
    ol_esleme.add_argument("--azami", type=int, default=5000)
    nexus = sub.add_parser("nexus")
    nexus_sub = nexus.add_subparsers(dest="islem", required=True)
    baslik = nexus_sub.add_parser("basliklar")
    baslik.add_argument("--kaynak", required=True)
    baslik.add_argument("--esleme", default="")
    baslik.add_argument("--kurulum", default="")
    nx_yukle = nexus_sub.add_parser("yukle")
    nx_yukle.add_argument("--kaynak", required=True)
    nx_yukle.add_argument("--esleme", required=True)
    nx_yukle.add_argument("--kuru", action="store_true")
    nx_yukle.add_argument("--kurulum", default="")
    nx_geri = nexus_sub.add_parser("geri-al")
    nx_geri.add_argument("--parti", required=True)
    nx_geri.add_argument("--onayla", action="store_true")
    nx_geri.add_argument("--kurulum", default="")
    nx_hex = nexus_sub.add_parser("anahtar-hex")
    nx_hex.add_argument("--dosya", required=True)
    nx_hex.add_argument("--cikti", required=True)
    nx_hex.add_argument("--ustune-yaz", action="store_true")
    nx_parmak = nexus_sub.add_parser("anahtar-parmak")
    nx_parmak.add_argument("--kurulum", default="")
    nx_parmak.add_argument("--yaz", action="store_true")
    sentetik = sub.add_parser("sentetik")
    sentetik_sub = sentetik.add_subparsers(dest="islem", required=True)
    yukle = sentetik_sub.add_parser("yukle")
    yukle.add_argument("--kuru", action="store_true")
    yukle.add_argument("--kurulum", default="")
    temizle = sentetik_sub.add_parser("temizle")
    temizle.add_argument("--onayla", action="store_true")
    temizle.add_argument("--kurulum", default="")
    ilerleme = sub.add_parser("ilerleme")
    ilerleme_sub = ilerleme.add_subparsers(dest="islem", required=True)
    ilerleme_sub.add_parser("izleme")
    ilerleme_sub.add_parser("olay-dagit")
    args = parser.parse_args(argv)
    if args.komut == "preflight":
        from mdorm.preflight import preflight

        from mdorm.machine_io import write_json

        report = preflight(args.port, args.path)
        write_json(report)
        return 0 if report["uygun"] else 2
    if args.komut == "openapi":
        return _openapi(args.output)
    if args.komut == "traceability":
        from mdorm.traceability import write_report

        path = write_report(Path("traceability/rapor.json"))
        print(path)
        return 0
    if args.komut == "audit":
        return _verify("audit")
    if args.komut == "access":
        return _verify("access")
    if args.komut == "certificate":
        return _verify("certificate")
    if args.komut == "trace":
        return _verify("trace")
    if args.komut == "outbox":
        return _outbox()
    if args.komut == "ilerleme":
        return _ilerleme(args.islem)
    if args.komut == "jobs" and args.islem == "night":
        return _night(args.window_minutes)
    if args.komut == "jobs":
        return _daily()
    if args.komut == "load":
        return _load(args.url, args.seconds, args.concurrency, args.warmup)
    if args.komut == "golden":
        return _golden(args.url, args.dataset)
    if args.komut == "fuzzy":
        return _fuzzy(args.url, args.esik, args.repeats, args.seed)
    if args.komut == "serve":
        return _serve()
    if args.komut == "ilk-yonetici":
        return _ilk_yonetici(args.kullanici, args.dosya, kurtarma=args.kurtarma)
    if args.komut == "kullanici-ekle":
        return _kullanici_ekle(args.kullanici, args.rol, args.sektor, args.firma, args.dosya)
    if args.komut == "sertifika":
        return _sertifika(args.sunucu, args.ip, args.profil, args.fqdn, args.dns, args.ip_ek)
    if args.komut == "pfx-ayikla":
        return _pfx(args.pfx, args.profil)
    if args.komut == "ag-plan":
        return _ag_plan()
    if args.komut == "altin-aday" and args.islem == "ice-aktar":
        return _altin_ice(args)
    if args.komut == "altin-aday" and args.islem == "disa-aktar":
        return _altin_dis(args)
    if args.komut == "sentetik":
        return _sentetik(args)
    if args.komut == "nexus":
        return _nexus(args)
    if args.komut == "aktarim":
        return _aktarim(args)
    if args.komut == "sicil":
        return _sicil(args)
    if args.komut == "dis-dogrula":
        return _dis_dogrula(args)
    if args.komut == "risk":
        return _risk(args)
    if args.komut == "tur-duzelt":
        return _tur_duzelt(args)
    if args.komut == "altin-isaret":
        return _altin_isaret(args)
    if args.komut == "kisi":
        import json

        from datetime import datetime, timezone

        from mdorm import kisi_kurum
        from mdorm.security import Principal

        _settings, session = _session()
        actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
        try:
            simdi = datetime.now(timezone.utc)
            sonuc = kisi_kurum.oner(session, actor, simdi) if args.islem == "oner" else kisi_kurum.yetki_denetle(session, actor, simdi)
            if args.kuru:
                session.rollback()
                sonuc = {**sonuc, "yazildi": False}
            else:
                session.commit()
            print(json.dumps(sonuc, ensure_ascii=False))
        finally:
            session.close()
        return 0
    if args.komut == "grup":
        import json
        from datetime import datetime, timezone

        from mdorm import grup_listesi
        from mdorm.security import Principal

        liste = grup_listesi.oku(args.dosya)
        _settings, session = _session()
        actor = Principal("yerel-komut:grup-listesi", "POZ-VERI-YON-01", "yerel-komut", ("VERI_YONETIMI",), (), ())
        try:
            sonuc = grup_listesi.yukle(session, actor, liste, datetime.now(timezone.utc), dosya_adi=Path(args.dosya).name)
            if args.kuru:
                session.rollback()
                sonuc = {**sonuc, "yazildi": False}
            else:
                session.commit()
                sonuc = {**sonuc, "yazildi": True}
            print(json.dumps(sonuc, ensure_ascii=False))
        finally:
            session.close()
        return 0
    if args.komut == "maliyet":
        import json
        from datetime import datetime, timezone

        from mdorm import maliyet_tasarim

        _settings, session = _session()
        try:
            sonuc = maliyet_tasarim.tohumla(session, datetime.now(timezone.utc))
            if args.kuru:
                session.rollback()
            else:
                session.commit()
            print(json.dumps({**sonuc, "yazildi": not args.kuru}, ensure_ascii=False))
        finally:
            session.close()
        return 0
    if args.komut == "urun-teknik":
        import json
        from datetime import datetime, timezone

        from mdorm import urun_teknik

        _settings, session = _session()
        try:
            sonuc = urun_teknik.tohumla(session, datetime.now(timezone.utc))
            if args.kuru:
                session.rollback()
            else:
                session.commit()
            print(json.dumps({**sonuc, "yazildi": not args.kuru}, ensure_ascii=False))
        finally:
            session.close()
        return 0
    if args.komut == "olcum":
        import json

        from mdorm import esleme_olcum

        _settings, session = _session()
        try:
            print(json.dumps(esleme_olcum.olc(session, azami=args.azami), ensure_ascii=False))
        finally:
            session.close()
        return 0
    return 2


def _aktarim(args) -> int:
    """Çıktıya yalnız sayılar yazılır; kimlik ve unvan yazılmaz. Terfi ekrandan, ikinci kişiyle yapılır."""
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    from sqlalchemy import text

    from mdorm import aktarim
    from mdorm.errors import MdormError
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), (), "")
    try:
        if args.islem == "yukle":
            sonuc = aktarim.yukle(session, actor, Path(args.dosya), args.kaynak, datetime.now(timezone.utc), firma_no=args.firma, sektor=args.sektor, fark=bool(args.fark))
            session.commit()
        elif args.islem == "yukle-kod":
            sonuc = aktarim.yukle_kod(session, actor, Path(args.dosya), args.veri_seti, args.kaynak, datetime.now(timezone.utc), firma_no=args.firma, sektor_yer=bool(args.sektor_yer), fark=bool(args.fark))
            session.commit()
        elif args.islem == "yukle-uretim":
            from mdorm import aktarim_uretim

            sonuc = aktarim_uretim.yukle(session, actor, Path(args.dosya), args.veri_seti, args.kaynak, datetime.now(timezone.utc), firma_no=args.firma, fark=bool(args.fark))
            session.commit()
        elif args.islem == "yukle-finans":
            from mdorm import aktarim_finans

            sonuc = aktarim_finans.yukle(session, actor, Path(args.dosya), args.veri_seti, args.kaynak, datetime.now(timezone.utc), firma_no=args.firma, fark=bool(args.fark))
            session.commit()
        elif args.islem == "uretim-terfi-say":
            from mdorm import uretim_terfi

            sonuc = uretim_terfi.terfi(session, actor, args.firma, datetime.now(timezone.utc), sektor=args.sektor, kuru=True, yetki_denetle=False)
            session.rollback()
        elif args.islem == "kapsam-onar":
            sonuc = aktarim.kapsam_onar(session, actor, datetime.now(timezone.utc))
            if args.kuru:
                session.rollback()
                sonuc = {"onarilacak": sonuc["onarilan"], "yazildi": False}
            else:
                session.commit()
        else:
            seti = session.execute(text("SELECT veri_seti FROM aktarim_parti WHERE id = :p"), {"p": args.parti}).scalar()
            sonuc = aktarim.ozet_getir(session, args.parti) if seti in (None, "is_ortagi") else aktarim.kod_ozet(session, args.parti)
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 2
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False))
    return 0


def _dis_dogrula(args) -> int:
    """Çıktıya yalnız sayılar yazılır; unvan ve numara yazılmaz."""
    import json
    import sys
    from datetime import datetime, timezone
    from pathlib import Path

    from mdorm import dis_dogrulama as dd

    if args.islem == "kaynaklar":
        ayar = dd.ayar_oku()
        print(json.dumps({"etkin": ayar.etkin, "kaynaklar": [
            {"kod": k.kod, "ad": k.ad, "ulkeler": list(k.ulkeler), "numara": k.numara, "hazir": ayar.hazir(k.kod),
             "anahtar_degiskeni": k.anahtar, "resmi_sayfa": k.adres} for k in dd.KAYNAKLAR.values()]}, ensure_ascii=False, indent=1))
        return 0
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    simdi = datetime.now(timezone.utc)
    try:
        if args.islem == "ozet":
            sonuc = dd.ozet(session)
        elif args.islem == "tara":
            satirlar = dd.liste_oku(Path(args.dosya)) if args.dosya else []
            if args.kayitli:
                satirlar += dd.kayitli_adaylar(session)
            if args.yenile:
                satirlar += dd.yenile_listesi(session)
            if not satirlar:
                print(json.dumps({"durum": "LISTE_BOS"}, ensure_ascii=False))
                return 2
            sonuc = dd.tara(session, actor, simdi, satirlar, kuru=args.kuru, kaynaklar=set(args.kaynak) or None,
                            ulkeler={u.upper() for u in args.ulke} or None, yenile_gun=0 if args.yenile else args.yenile_gun,
                            azami=args.azami,
                            ilerleme=lambda d: print(json.dumps(d, ensure_ascii=False), file=sys.stderr, flush=True))
            sonuc["liste"] = len(satirlar)
        else:
            satirlar = dd.liste_oku(Path(args.dosya)) if args.dosya else dd.yenile_listesi(session)
            sonuc = dd.acik_veri(session, actor, simdi, ulke=args.ulke, dosya=Path(args.sicil_dosyasi), satirlar=satirlar,
                                 no_sutun=args.no_sutun, ad_sutun=args.ad_sutun, durum_sutun=args.durum_sutun,
                                 faal_degerleri=args.faal_deger, adres_sutun=args.adres_sutun, ayrac=args.ayrac,
                                 kodlama=args.kodlama, kuru=args.kuru, kaynak_adi=args.kaynak_adi)
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False, default=str))
    return 0


def _sicil(args) -> int:
    """Çıktıya yalnız sayılar yazılır; unvan, numara ve kişi yazılmaz."""
    import json
    from datetime import datetime, timezone

    from sqlalchemy import text

    from mdorm import sicil
    from mdorm.errors import MdormError
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    try:
        if args.islem == "sorgula":
            sonuc = sicil.toplu_sorgu(session, actor, datetime.now(timezone.utc), kart=args.kart, azami=args.azami,
                                      party_ids=args.party_id or None, yenile_gun=args.yenile_gun, bekle=args.bekle,
                                      kaynak=args.kaynak)
        elif args.islem == "kyb-tara":
            import sys

            from mdorm import kyb

            simdi = datetime.now(timezone.utc)
            sonuc = kyb.tara(session, actor, simdi, azami=args.azami, party_ids=args.party_id or None,
                             yenile_gun=args.yenile_gun, kuru=args.kuru,
                             ilerleme=lambda d: print(json.dumps(d, ensure_ascii=False), file=sys.stderr, flush=True))
            if args.risk and not args.kuru:
                from mdorm import risk

                ids = [r[0] for r in session.execute(
                    text("SELECT DISTINCT party_id FROM party_sicil WHERE kaynak = :k"), {"k": kyb.KAYNAK})]
                sonuc["risk"] = risk.hesapla(session, actor, datetime.now(timezone.utc), party_ids=ids) if ids else {}
        elif args.islem == "kyb-aday-yukle":
            from pathlib import Path

            from mdorm import kyb_aday
            from mdorm.errors import MdormError as _ME

            try:
                sonuc = kyb_aday.yukle(session, actor, datetime.now(timezone.utc), dosya=Path(args.dosya), kuru=args.kuru)
            except _ME as exc:
                session.rollback()
                print(json.dumps({"durum": "HATA", "neden": exc.mesaj}, ensure_ascii=False))
                return 2
        elif args.islem == "turet":
            from mdorm import sicil_turet

            sonuc = sicil_turet.calistir(session, actor, datetime.now(timezone.utc), kuru=args.kuru, party_ids=args.party_id)
        elif args.islem == "kyb-rapor-yukle":
            from pathlib import Path

            from mdorm import kyb_rapor

            try:
                sonuc = kyb_rapor.yukle(session, actor, datetime.now(timezone.utc), party_id=args.party_id,
                                        klasor=Path(args.klasor), kuru=args.kuru)
            except kyb_rapor.RaporHatasi as exc:
                session.rollback()
                print(json.dumps({"durum": "HATA", "neden": str(exc)}, ensure_ascii=False))
                return 2
            if args.risk and not args.kuru:
                from mdorm import risk

                sonuc["risk"] = risk.hesapla(session, actor, datetime.now(timezone.utc), party_ids=[args.party_id])
        elif args.islem == "ayar":
            from mdorm import tobb

            sonuc = tobb.ayar_oku().acik()
        elif args.islem == "bakiye":
            from mdorm import tobb

            ayar = tobb.ayar_oku()
            if not (ayar.etkin and ayar.hazir()):
                sonuc = {"durum": "KAPALI" if not ayar.etkin else "ANAHTAR_YOK"}
            else:
                tasima = tobb.HttpTasima()
                try:
                    sonuc = tobb.bakiye(ayar, tasima)
                finally:
                    tasima.close()
        else:
            r = session.execute(text(
                """
                SELECT (SELECT count(*) FROM party WHERE party_type = 'TUZEL' AND status = 'AKTIF') AS tuzel,
                       (SELECT count(DISTINCT party_id) FROM party_sicil) AS sicilli,
                       (SELECT count(*) FROM party_sicil) AS sorgu,
                       (SELECT count(*) FROM party_sicil WHERE bulunamadi) AS bulunamadi,
                       (SELECT count(*) FROM party_sicil_kisi WHERE tur = 'YETKILI') AS yetkili,
                       (SELECT count(*) FROM party_sicil_kisi WHERE tur = 'ORTAK') AS ortak,
                       (SELECT coalesce(sum(harcanan), 0) FROM sicil_butce_gun WHERE kaynak = 'TOBB') AS harcanan_tl,
                       (SELECT coalesce(sum(spent_usd), 0) FROM apivom_budget_day) AS harcanan_usd
                """)).mappings().one()
            sonuc = {k: str(v) for k, v in r.items()}
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 2
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False))
    return 0


def _risk(args) -> int:
    """Risk kural katmanı. Çıktıya yalnız sayılar yazılır."""
    import json
    from datetime import datetime, timezone

    from mdorm import risk
    from mdorm.errors import MdormError
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    try:
        if args.islem == "hesapla":
            sonuc = risk.hesapla(session, actor, datetime.now(timezone.utc), party_ids=args.party_id or None, azami=args.azami)
        else:
            sonuc = risk.ozet(session)
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 2
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False))
    return 0


def _altin_isaret(args) -> int:
    """Altın kayıt işareti önerisi. Çıktıya yalnız sayılar yazılır."""
    import json
    from datetime import datetime, timezone

    from mdorm import altin_isaret
    from mdorm.errors import MdormError
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut:altin-isaret", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    try:
        sonuc = altin_isaret.oner(session, actor, datetime.now(timezone.utc), kuru=args.kuru)
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 2
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False))
    return 0


def _tur_duzelt(args) -> int:
    """Kart türü düzeltme önerisi. Çıktıya yalnız sayılar yazılır."""
    import json
    from datetime import datetime, timezone

    from mdorm import tur_duzeltme
    from mdorm.errors import MdormError
    from mdorm.security import Principal

    _settings, session = _session()
    actor = Principal("yerel-komut:tur-duzelt", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), ())
    try:
        sonuc = tur_duzeltme.oner(session, actor, datetime.now(timezone.utc), kuru=args.kuru)
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 2
    finally:
        session.close()
    print(json.dumps(sonuc, ensure_ascii=False))
    return 0


def _session():
    from mdorm.config import get_settings
    from mdorm.db import make_engine, make_session_factory

    settings = get_settings()
    return settings, make_session_factory(make_engine(settings.database_url))()


_GIZLI_ANAHTAR = {
    "MDORM_DATABASE_URL",
    "MDORM_DATABASE_URL_OWNER",
    "MDORM_KARAR_BILET",
    "MDORM_BACKUP_KEY",
    "MDORM_DB_APP_PASSWORD",
    "MDORM_DB_OWNER_PASSWORD",
    "MDORM_PG_SUPER_PASSWORD",
    "MDORM_OIDC_CLIENT_SECRET",
    "MDORM_NEXUS_KEY",
}


def _baglanti_adi(url: str) -> tuple[str, str | None]:
    ham = (url or "").strip()
    if not ham:
        return "", None
    govde = ham.split("?", 1)[0]
    if ":" not in govde:
        return "", "Kurulum sır dosyasında veritabanı adı yok."
    if govde.split(":", 1)[0].lower() == "http":
        return "", "Duz HTTP reddedildi."
    kes = govde.rfind("/")
    if kes < 0 or kes >= len(govde) - 1:
        return "", "Kurulum sır dosyasında veritabanı adı yok."
    return govde[kes + 1 :], None


def _uygulama_url() -> str:
    from mdorm.config import komut_database_url

    return komut_database_url() or os.environ.get("MDORM_DATABASE_URL", "")


def _sahip_url() -> str:
    from mdorm.config import komut_database_url_owner

    return komut_database_url_owner() or os.environ.get("MDORM_DATABASE_URL_OWNER", "")


def _kurulum_ortam(yol: str) -> str | None:
    """Kurulum kökünü okur. Bağlantı adresleri ortama yazılmaz. Hata metni sır taşımaz."""
    from mdorm.config import get_settings, komut_gizli_kur, komut_gizli_sil
    from mdorm.grants import DEV_BILET, bilet_oku

    komut_gizli_sil()
    if yol:
        kok = Path(yol)
        if not (kok / "secrets" / "mdorm-dev.env").is_file():
            return "Kurulum kökünde secrets/mdorm-dev.env yok."
        if not (kok / "sir" / "karar.bilet").is_file():
            return "Kurulum kökünde sir/karar.bilet yok."
    else:
        kok = Path.cwd()
        if not (kok / "secrets" / "mdorm-dev.env").is_file():
            return None
    degerler: dict[str, str] = {}
    for satir in (kok / "secrets" / "mdorm-dev.env").read_text(encoding="utf-8").splitlines():
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        ad, deger = satir.split("=", 1)
        degerler[ad.strip()] = deger.strip()
    uygulama = degerler.get("MDORM_DATABASE_URL", "")
    sahip = degerler.get("MDORM_DATABASE_URL_OWNER", "")
    uygulama_adi, hata = _baglanti_adi(uygulama)
    if hata:
        return hata
    sahip_adi, hata = _baglanti_adi(sahip)
    if hata:
        return hata
    if (uygulama_adi or "").casefold() in {"postgres", "prod"} or (sahip_adi or "").casefold() in {"postgres", "prod"}:
        return "Bu veritabanı reddedildi."
    if uygulama_adi and sahip_adi and uygulama_adi != sahip_adi:
        return "Sahip bağlantısının veritabanı uygulama ile aynı değil."
    komut_gizli_kur(url=uygulama, sahip=sahip)
    for ad, deger in degerler.items():
        if ad.startswith("MDORM_") and ad not in _GIZLI_ANAHTAR and not os.environ.get(ad):
            os.environ[ad] = deger
    bilet = kok / "sir" / "karar.bilet"
    if bilet.is_file():
        if not os.environ.get("MDORM_KARAR_BILET_DOSYA"):
            os.environ["MDORM_KARAR_BILET_DOSYA"] = str(bilet)
        try:
            metin = bilet_oku(bilet)
        except Exception:
            return "Karar bileti dosyası okunamadı."
        if not metin or metin == DEV_BILET:
            return "Karar bileti dosyası okunamadı."
        komut_gizli_kur(bilet=metin)
    if not os.environ.get("MDORM_ENV"):
        os.environ["MDORM_ENV"] = "DEV"
    if os.environ.get("MDORM_ENV") == "DEV" and not os.environ.get("MDORM_ALLOW_SYNTHETIC_OIDC") and not os.environ.get("MDORM_AUTH_LOCAL") and not os.environ.get("MDORM_OIDC_ISSUER"):
        os.environ["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1"
    if not os.environ.get("MDORM_PORT"):
        manifest = kok / "install-manifest.json"
        if manifest.is_file():
            try:
                port = json.loads(manifest.read_text(encoding="utf-8")).get("port")
            except (OSError, json.JSONDecodeError, ValueError):
                port = None
            if port:
                os.environ["MDORM_PORT"] = str(int(port))
    get_settings.cache_clear()
    return None


def _karar_bilet_yukle() -> bool:
    """Sunucu ile aynı dosya. Sır ortam değişkenine yazılmaz ve yazdırılmaz."""
    from mdorm.config import get_settings, komut_bilet, komut_gizli_kur
    from mdorm.grants import DEV_BILET, bilet_oku

    if komut_bilet() and komut_bilet() != DEV_BILET:
        return True
    dosya = os.environ.get("MDORM_KARAR_BILET_DOSYA")
    if not dosya:
        try:
            dosya = get_settings().karar_bilet_dosya
        except Exception:
            dosya = None
    if dosya:
        try:
            metin = bilet_oku(dosya)
        except Exception:
            return False
        if not metin or metin == DEV_BILET:
            return False
        komut_gizli_kur(bilet=metin)
        return True
    try:
        settings = get_settings()
    except Exception:
        return False
    return bool(settings.karar_bilet) and settings.karar_bilet != DEV_BILET


def _ayni_yol(sol: Path, sag: Path) -> bool:
    if os.path.normcase(os.path.abspath(sol)) == os.path.normcase(os.path.abspath(sag)):
        return True
    try:
        return sol.exists() and sag.exists() and os.path.samefile(sol, sag)
    except OSError:
        return False


def _anahtar_hex(kaynak: Path, cikti: Path, ustune: bool = False) -> int:
    """Ham anahtarı yeni dosyaya yazar. Standart çıktıya anahtar basılmaz."""
    from mdorm.dosya_acl import replace_private
    from mdorm.nexus_maske import anahtar_kodlama_red, ham_anahtar_bayt, metin_anahtar_mi

    if _ayni_yol(kaynak, cikti):
        print("Çıktı kaynak dosyasıyla aynı.")
        return 3
    if not kaynak.is_file():
        print("Maske anahtarı yok.")
        return 3
    if cikti.exists() and not ustune:
        print("Çıktı dosyası var.")
        return 3
    ham = kaynak.read_bytes()
    if anahtar_kodlama_red(ham):
        print("Maske anahtarı metin kodlaması.")
        return 3
    if metin_anahtar_mi(ham):
        print("Maske anahtarı zaten metin.")
        return 3
    govde = ham_anahtar_bayt(ham)
    if len(govde) < 32 or len(set(govde)) < 8:
        print("Maske anahtarı kısa.")
        return 3
    try:
        replace_private(cikti, (govde.hex() + "\n").encode("ascii"))
    except OSError:
        print("Maske anahtarı yazılamadı.")
        return 3
    print("Maske anahtarı yazıldı.")
    return 0


def _nexus(args) -> int:
    from mdorm.errors import MdormError
    from mdorm.nexus_oku import basliklar, geri_al, yukle
    from mdorm.sentetik_yukle import prod_mu

    if args.islem == "anahtar-hex":
        return _anahtar_hex(Path(args.dosya), Path(args.cikti), bool(args.ustune_yaz))
    if args.islem == "anahtar-parmak":
        from mdorm.nexus_maske import anahtar_oku, anahtar_parmak, parmak_yaz

        kok = Path(getattr(args, "kurulum", "") or ".")
        try:
            anahtar = anahtar_oku(kok)
        except MdormError as exc:
            print(exc.mesaj)
            return 3
        imza = parmak_yaz(kok, anahtar) if args.yaz else anahtar_parmak(anahtar)
        print(f"parmak\t{imza}")
        return 0
    if prod_mu():
        print("PROD ortamında sentetik komut kapalıdır.")
        return 3
    if args.islem == "basliklar":
        try:
            esleme = Path(args.esleme) if getattr(args, "esleme", "") else None
            for satir in basliklar(Path(args.kaynak), esleme):
                if satir.get("uyari"):
                    print(f"uyari\t{satir['uyari']}\t{satir.get('sutun', 0)}")
                else:
                    print(f"{satir['dosya']}\t{satir['satir']}\t{satir['baslik']}")
        except MdormError as exc:
            print(exc.mesaj)
            return 3
        return 0
    hata = _kurulum_ortam(getattr(args, "kurulum", "") or "")
    if hata:
        print(hata)
        return 3
    if prod_mu():
        print("PROD ortamında sentetik komut kapalıdır.")
        return 3
    if not _sahip_url():
        print("Kurulum sır dosyasında sahip bağlantısı yok.")
        return 3
    from mdorm.db import make_engine, make_session_factory

    kok = Path(getattr(args, "kurulum", "") or ".")
    session = make_session_factory(make_engine(_sahip_url()))()
    try:
        if args.islem == "yukle":
            sonuc = yukle(session, Path(args.kaynak), Path(args.esleme), kok, kuru=bool(args.kuru))
            if args.kuru or not sonuc["yazilan"]:
                session.rollback()
            else:
                session.commit()
            print(f"satir\t{sonuc['satir']}")
            print(f"kuyruk\t{sonuc['kuyruk']}")
            print(f"hata\t{sonuc['hata']}")
            for kod, adet in sorted((sonuc.get("kodlar") or {}).items()):
                print(f"kod\t{kod}\t{adet}")
            print(f"yazilan\t{sonuc['yazilan']}")
            for satir in sonuc.get("dosyalar") or []:
                print(
                    "dosya\t{dosya}\tsatir\t{satir}\tyazilan\t{yazilan}\tRED\t{RED}\tZORUNLU\t{ZORUNLU}\tENUM\t{ENUM}\tTIP\t{TIP}".format(
                        **satir
                    )
                )
            if sonuc.get("yetim"):
                print(f"uyari\tyetim\t{sonuc['yetim']}")
            if sonuc.get("uyari_kolon"):
                print(f"uyari\tkolon\t{sonuc['uyari_kolon']}")
            if sonuc.get("uyari_paket"):
                print(f"uyari\tpaket_disi\t{sonuc['uyari_paket']}")
            if sonuc.get("eslenmemis"):
                print(f"uyari\teslenmemis_dosya\t{sonuc['eslenmemis']}")
            if sonuc.get("bicim"):
                print(f"bicim\t{sonuc['bicim']}")
            if sonuc.get("uyari_butunluk"):
                print("uyari\tbutunluk\tatlandi")
            if sonuc.get("uyari_anahtar"):
                print("uyari\tanahtar_parmak\t1")
            print(f"anahtar_surumu\t{sonuc.get('anahtar_surumu', '0')}")
            if sonuc.get("uyari_anahtar_surumu"):
                print("uyari\tanahtar_surumu_farkli\t1")
            if sonuc["parti"]:
                print(f"parti\t{sonuc['parti']}")
            if sonuc["hata"] and sonuc["parti"]:
                print(f"kısmi yazıldı; geri almak için: geri-al --parti {sonuc['parti']}")
            return 0 if sonuc["hata"] == 0 else 3
        if args.islem == "geri-al":
            if not args.onayla:
                print("Geri alma onay ister.")
                return 3
            geri_al(session, args.parti)
            session.commit()
            print(f"parti\t{args.parti}")
            print("silindi\t1")
            return 0
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 3
    finally:
        session.close()
    return 2


def _sentetik(args) -> int:
    from mdorm.errors import MdormError
    from mdorm.sentetik_yukle import planla, prod_mu, temizle, yukle

    if prod_mu():
        print("PROD ortamında sentetik komut kapalıdır.")
        return 3
    hata = _kurulum_ortam(getattr(args, "kurulum", "") or "")
    if hata:
        print(hata)
        return 3
    if prod_mu():
        print("PROD ortamında sentetik komut kapalıdır.")
        return 3
    if args.islem == "yukle" and not args.kuru and not _uygulama_url():
        print("Kurulum sır dosyasında uygulama bağlantısı yok.")
        return 3
    if args.islem == "yukle" and not args.kuru and not _sahip_url():
        print("Kurulum sır dosyasında sahip bağlantısı yok.")
        return 3
    if args.islem == "temizle" and not _sahip_url():
        print("Kurulum sır dosyasında sahip bağlantısı yok.")
        return 3
    if args.islem == "yukle" and not args.kuru and not _karar_bilet_yukle():
        print("Karar bileti dosyası okunamadı.")
        return 3
    if args.islem == "yukle" and args.kuru:
        for satir in planla():
            print(f"{satir['alan']}\t{satir['oge']}\t{satir['adet']}")
        return 0
    from mdorm.db import make_engine, make_session_factory

    if args.islem == "yukle":
        session = make_session_factory(make_engine(_sahip_url()))()
        try:
            sonuc = yukle(session)
            session.commit()
        except MdormError as exc:
            session.rollback()
            print(exc.mesaj)
            return 3
        finally:
            session.close()
        for satir in sonuc["plan"]:
            print(f"{satir['alan']}\t{satir['oge']}\t{satir['adet']}")
        print(f"yazilan\t{sonuc['yazilan']}")
        return 0
    sahip = _sahip_url()
    if not sahip:
        print("Temizleme sahip bağlantısı ister.")
        return 3
    session = make_session_factory(make_engine(sahip))()
    try:
        sonuc = temizle(session, onayla=bool(args.onayla))
        if args.onayla:
            session.commit()
        else:
            session.rollback()
    except MdormError as exc:
        session.rollback()
        print(exc.mesaj)
        return 3
    finally:
        session.close()
    for satir in sonuc["satirlar"]:
        if satir["adet"]:
            print(f"{satir['tablo']}\t{satir['adet']}")
    for satir in sonuc.get("atlanan") or []:
        print(f"atlandi\t{satir['tablo']}\t{satir['kod']}")
    print("onayla" if args.onayla else "kuru")
    return 3 if sonuc.get("atlanan") else 0


def _verify(kind: str) -> int:
    from mdorm.auditlog import verify_access, verify_audit, verify_certificate, verify_trace

    _settings, session = _session()
    try:
        report = {
            "audit": verify_audit,
            "trace": verify_trace,
            "access": verify_access,
            "certificate": verify_certificate,
        }[kind](session)
    finally:
        session.close()
    from mdorm.machine_io import write_json

    if _settings.chain_head_dir and report.get("son_ozet"):
        from pathlib import Path

        directory = Path(_settings.chain_head_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{kind}.head").write_text(report["son_ozet"] + "\n", encoding="ascii")
    write_json(report)
    return 0 if report["tamam"] else 1


def _openapi(output: str) -> int:
    import yaml

    from mdorm.config import get_settings
    from mdorm.main import create_app

    app = create_app(get_settings())
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(app.openapi(), allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(path)
    return 0


def _outbox() -> int:
    from mdorm.config import get_settings
    from mdorm.outbox import publish_pending

    settings = get_settings()
    if not settings.sim_broker_dir:
        from mdorm.machine_io import write_json

        write_json(
            {
                "uygun": False,
                "kod": "SIM_YOK",
                "mesaj": "Simülasyon dizini yapılandırılmadı (MDORM_SIM_BROKER_DIR). Canlı RabbitMQ kapalı.",
            },
            sys.stderr,
        )
        return 3
    _settings, session = _session()
    try:
        count = publish_pending(session, Path(settings.sim_broker_dir))
        session.commit()
    finally:
        session.close()
    from mdorm.machine_io import write_json

    write_json({"yayinlanan": count, "hedef": "sim"})
    return 0


def _ilerleme(islem: str) -> int:
    from mdorm.config import get_settings
    from mdorm.machine_io import write_json

    settings = get_settings()
    _settings, session = _session()
    try:
        if islem == "izleme":
            from mdorm.ilerleme import izleme_kos
            from mdorm.party import utcnow

            rapor = izleme_kos(session, utcnow(), acik=settings.izleme_acik, tckn=settings.izleme_tckn)
        else:
            from datetime import datetime, timezone

            from mdorm.olay_tasima import WebhookTasima, dagit

            secret = None
            if settings.olay_webhook_acik and settings.olay_imza_dosya:
                from pathlib import Path

                from mdorm.clm_gate import assert_secret_acl

                path = Path(settings.olay_imza_dosya)
                if path.is_file():
                    assert_secret_acl(path)
                    raw = path.read_text(encoding="utf-8")
                    token = ""
                    for line in raw.splitlines():
                        if line.startswith("hmac="):
                            token = line.split("=", 1)[1].strip()
                    value = token or raw.strip()
                    if len(value) >= 16:
                        secret = value.encode("utf-8")
            izin = frozenset(parca.strip().lower() for parca in (settings.olay_uc_izin or "").split(",") if parca.strip())
            rapor = dagit(
                session,
                datetime.now(timezone.utc),
                acik=settings.olay_webhook_acik,
                secret=secret,
                tasima=WebhookTasima() if settings.olay_webhook_acik else None,
                izin=izin,
            )
        session.commit()
    finally:
        session.close()
    write_json(rapor)
    return 0


def _daily() -> int:
    """Elle çalışan doğrulama. Görev zamanlayıcısına yazılmaz. MDM-F-014"""
    from mdorm.auditlog import verify_access, verify_audit, verify_certificate, verify_trace
    from mdorm.machine_io import write_json

    _settings, session = _session()
    try:
        audit = verify_audit(session)
        trace = verify_trace(session)
        access = verify_access(session)
        certificate = verify_certificate(session)
    finally:
        session.close()
    report = {
        "audit": audit,
        "trace": trace,
        "erisim": access,
        "imha": certificate,
        "kalite": {
            "uygun": False,
            "kod": "PARAMETRE_KATALOGU_YOK",
            "mesaj": "Kalite ağırlığı ve eşiği yapılandırılmadı. Sorun kaydı açılmadı.",
        },
        "zamanlanmis_gorev": False,
    }
    write_json(report)
    return 0 if audit["tamam"] and trace["tamam"] and access["tamam"] and certificate["tamam"] else 1


def _night(window: int | None) -> int:
    from mdorm.machine_io import write_json
    from mdorm.nightjob import run

    try:
        _settings, session = _session()
        try:
            report = run(session, window)
        finally:
            session.close()
    except Exception as exc:
        from mdorm.errors import MdormError

        if isinstance(exc, MdormError):
            write_json({"uygun": False, "kod": exc.kod, "mesaj": exc.mesaj})
            return 2
        raise
    write_json(report)
    return 0


def _pin(url: str) -> None:
    from mdorm.netguard import require_loopback

    require_loopback(url)


def _load(url: str, seconds: float, concurrency: int, warmup: float) -> int:
    _pin(url)
    from mdorm.loadrun import benchmark
    from mdorm.machine_io import write_json

    report = benchmark(url, seconds, concurrency, warmup)
    write_json(report)
    return 0 if report["p95_sonuc"] == "PASS" and report["hiz_sonuc"] == "PASS" else 1


def _golden(url: str, dataset: str) -> int:
    _pin(url)
    from pathlib import Path

    from mdorm.golden import publish_http
    from mdorm.machine_io import write_json

    write_json(publish_http(url, Path(dataset)))
    return 0


def _fuzzy(url: str, esik: float, repeats: int, seed: int) -> int:
    _pin(url)
    import httpx

    from mdorm.fuzzybench import measure
    from mdorm.machine_io import write_json

    if seed:
        from urllib.parse import urlparse

        from mdorm.config import get_settings
        from mdorm.db import make_engine, make_session_factory
        from mdorm.fuzzybench import seed_parties

        settings = get_settings()
        parsed = urlparse(settings.database_url)
        if (parsed.hostname or "") not in {"127.0.0.1", "localhost"} or not (parsed.path or "").endswith("mdorm_test"):
            write_json({"uygun": False, "kod": "LAB", "mesaj": "Arama kümesi yalnız geri döngüdeki mdorm_test içine yazılır."})
            return 2
        session = make_session_factory(make_engine(settings.database_url))()
        try:
            seed_parties(session, seed)
            session.commit()
        finally:
            session.close()
    report = measure(url, ["SENTETIK İstanbul", "Iğdır", "Şırnak", "izmir"], esik, repeats)
    report["kume"] = seed or None
    write_json(report)
    return 0 if report["p95_sonuc"] == "PASS" else 1


def _serve() -> int:
    import uvicorn

    from mdorm.config import get_settings
    from mdorm.preflight import preflight

    from mdorm.machine_io import write_json

    settings = get_settings()
    report = preflight(settings.port)
    if not report["uygun"]:
        write_json(report, sys.stderr)
        return 2
    from mdorm.grants import grant_report

    grants = grant_report(settings.database_url)
    if not grants["uygun"]:
        write_json(grants, sys.stderr)
        return 2
    kwargs = {}
    if settings.https_enabled:
        if not settings.tls_cert or not settings.tls_key:
            write_json({"uygun": False, "kod": "SERTIFIKA", "mesaj": "HTTPS için sertifika ve anahtar yolu gerekir."}, sys.stderr)
            return 2
        kwargs["ssl_certfile"] = settings.tls_cert
        kwargs["ssl_keyfile"] = settings.tls_key
    uvicorn.run("mdorm.main:create_app", factory=True, host=settings.host, port=settings.port, **kwargs)
    return 0


def _sil_sifre(path) -> None:
    from mdorm.dosya_acl import allow_replace

    if path.is_file():
        allow_replace(path)
        path.unlink()


def _ilk_yonetici(username: str, path: str, *, kurtarma: bool = False) -> int:
    from pathlib import Path

    from sqlalchemy import text

    from mdorm.dosya_acl import replace_private
    from mdorm.hesap import create_user, random_password

    target = Path(path)
    try:
        _settings, session = _session()
    except Exception:
        print("yazilmadi")
        print("Veritabani baglantisi yok. Hesap yazilmadi. Parola basilmadi.")
        return 2
    try:
        existing = session.execute(
            text("SELECT id FROM app_user WHERE username = :u"),
            {"u": username.strip().lower()},
        ).first()
        if existing is not None:
            print("yazilmadi")
            print(f"Yonetici zaten var. Sifirlama: POST /v1/kullanicilar/{existing.id}/sifre-sifirla")
            return 2
        etkin = session.execute(
            text("SELECT count(*) FROM app_user WHERE active AND 'BT_YONETICISI' = ANY(roles)")
        ).scalar()
        if etkin and not kurtarma:
            print("yazilmadi")
            print("Etkin yonetici var. Yeni yonetici bu komutla acilmaz. Kimse giremiyorsa: --kurtarma")
            return 2
    finally:
        session.close()
    wrote = False
    if target.is_file():
        password = target.read_text(encoding="utf-8").strip()
        if not password:
            print("yazilmadi")
            print("Parola dosyasi bos. Uzerine yazilmadi. Hesap olusmadi. Parola basilmadi.")
            return 2
    else:
        password = random_password()
        replace_private(target, (password + "\n").encode("utf-8"))
        wrote = True
    _settings, session = _session()
    try:
        create_user(session, username, password, "bt", must_change=True, acan="yerel-komut-kurtarma" if kurtarma else "yerel-komut")
        session.commit()
    except Exception:
        session.rollback()
        if wrote:
            _sil_sifre(target)
        print("yazilmadi")
        print("Hesap olusmadi. Parola basilmadi.")
        return 2
    finally:
        session.close()
    print("yazildi")
    return 0


def _kullanici_ekle(username: str, rol: str, sektor: str, firma: str, path: str) -> int:
    from pathlib import Path

    from mdorm.hesap import assign_scope, create_user, random_password
    from mdorm.security import Principal

    if rol.strip().lower() == "bt":
        print("yazilmadi")
        return 2
    password = random_password()
    target = Path(path)
    from mdorm.dosya_acl import replace_private

    replace_private(target, (password + "\n").encode("utf-8"))
    _settings, session = _session()
    actor = Principal("yerel-komut", "POZ-BT-01", "yerel-komut", ("BT_YONETICISI",), (), (), "")
    try:
        user_id = create_user(session, username, password, rol, must_change=True)
        assign_scope(session, actor, user_id, sektor, firma, "yerel")
    except Exception:
        session.rollback()
        _sil_sifre(target)
        print("yazilmadi")
        return 2
    finally:
        session.close()
    print("yazildi")
    return 0


def _sertifika(sunucu: str, ip: str, profil: str, fqdn: str = "", dns: list[str] | None = None, ipler: list[str] | None = None) -> int:
    from pathlib import Path

    from mdorm.machine_io import write_json
    from mdorm.tls import plan_sertifika, san_kayitlari, yaz_kendinden_imzali

    plan = plan_sertifika(profil, sunucu, ip)
    yaz_kendinden_imzali(Path(plan["sertifika"]), Path(plan["anahtar"]), sunucu, ip, dns, ipler, fqdn)
    kayit = san_kayitlari(sunucu, ip, dns, ipler, fqdn)
    write_json({"uygun": True, "sertifika": plan["sertifika"], "anahtar": plan["anahtar"], "depo": False, "dns": kayit["dns"], "ip": kayit["ip"]})
    return 0


def _pfx(path: str, profil: str) -> int:
    import os
    from pathlib import Path

    from mdorm.machine_io import write_json
    from mdorm.tls import plan_sertifika, pfx_ayikla

    plan = plan_sertifika(profil, "kurum", "127.0.0.1")
    password = os.environ.get("MDORM_PFX_SIFRE") or None
    pfx_ayikla(Path(path), Path(plan["sertifika"]), Path(plan["anahtar"]), password)
    write_json({"uygun": True, "sertifika": plan["sertifika"], "anahtar": plan["anahtar"], "depo": False})
    return 0


def _ag_plan() -> int:
    from mdorm.ag import plan_ag_ac
    from mdorm.machine_io import read_json_stdin, write_json

    facts = read_json_stdin()
    plan = plan_ag_ac(
        facts.get("manifest"),
        str(facts.get("dinleme") or ""),
        facts.get("izinli_ag") or [],
        kimlik=bool(facts.get("kimlik")),
        https=bool(facts.get("https")),
        program=str(facts.get("program") or ""),
        sifir_ag=bool(facts.get("sifir_ag")),
    )
    write_json(plan)
    return 0 if plan["uygun"] else 2


def _altin_yaz(govde: dict) -> None:
    import json

    sys.stdout.write(json.dumps({"adet": govde.get("adet"), "yeni": govde.get("yeni"), "ozet": govde.get("ozet")}, ensure_ascii=False) + "\n")


def _altin_ice(args) -> int:
    from pathlib import Path

    from mdorm.altin_aday import ice_csv, ice_dpapi_dosya
    from mdorm.errors import MdormError
    from mdorm.party import utcnow

    _settings, session = _session()
    try:
        if args.stdin:
            ozet = (args.dosya_ozet or "").strip().lower()
            if len(ozet) != 64 or not str(args.satir_sayisi).isdigit():
                sys.stderr.write("Dosya özeti veya satır sayısı yok.\n")
                return 2
            govde = ice_csv(session, sys.stdin.buffer.read(), ozet, int(args.satir_sayisi), utcnow())
        else:
            if not args.dosya:
                sys.stderr.write("Dosya gerekir.\n")
                return 2
            govde = ice_dpapi_dosya(session, Path(args.dosya), utcnow())
        session.commit()
    except MdormError as exc:
        session.rollback()
        sys.stderr.write(exc.kod + "\n")
        return 2
    except Exception:
        session.rollback()
        sys.stderr.write("HATA\n")
        return 2
    finally:
        session.close()
    _altin_yaz(govde)
    return 0


def _altin_dis(args) -> int:
    from pathlib import Path

    from mdorm.altin_aday import disa_yaz
    from mdorm.errors import MdormError

    _settings, session = _session()
    try:
        govde = disa_yaz(session, Path(args.cikti), Path(args.anahtar_dosyasi))
    except MdormError as exc:
        session.rollback()
        sys.stderr.write(exc.kod + "\n")
        return 2
    except Exception:
        session.rollback()
        sys.stderr.write("HATA\n")
        return 2
    finally:
        session.close()
    _altin_yaz({"adet": govde["adet"], "ozet": govde["ozet"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
