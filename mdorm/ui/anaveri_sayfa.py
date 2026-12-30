"""Ana veri okuma sayfaları. Yazma yoktur. Kimlik maskelenir."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text

from mdorm.present import mask_tree
from mdorm.scope import can_see
from mdorm.sentetik_yukle import planla

_SAYFA = 20

_TABLO = {
    1: ("bank_master", "collection_channel", "cash_position", "finance_instrument"),
    2: ("cost_snapshot", "price_node", "maliyet_tasarim"),
    3: ("quality_standard",),
    4: ("brand",),
    5: ("location",),
    6: ("party",),
    7: ("logistics_service",),
    8: ("customs_file",),
    9: ("shared_service",),
    10: ("hr_position", "hr_employee", "training_catalog", "rotation_record", "payroll_reference"),
    11: ("reporting_node", "org_unit"),
    12: ("product", "bom_header", "bom_line", "routing_header", "routing_operation", "product_lifecycle", "fixed_asset"),
    13: (
        "contract_card", "contract_template", "contract_type", "contract_critical_date",
        "contract_obligation", "contract_collateral_link", "authority_document",
        "license_permit", "kvkk_verbis", "kvkk_processor_agreement", "legal_dispute", "intellectual_property",
    ),
}

# sira, öğe adı -> tablo, görünen sütun, deneme kaydı süzgeci. Bu süzgeç yalnız ilk geliştirmede yazılan
# deneme (SENTETİK) kayıtlarını tanır; ekran bunları göstermez, sayıya katmaz.
_DENEME = {
    (1, "Şirketin tahsilat kanalları"): ("collection_channel", "name", "name LIKE 'SENTETİK tahsilat kanalı%'"),
    (1, "Online Tahsilat"): ("collection_channel", "name", "name LIKE 'SENTETİK online tahsilat%'"),
    (1, "Bankalar"): ("bank_master", "name", "code LIKE 'SENTETIK-BNK-%'"),
    (1, "DBS"): ("collection_channel", "name", "name LIKE 'SENTETİK DBS%'"),
    (1, "POSlar"): ("collection_channel", "name", "name LIKE 'SENTETİK POS%'"),
    (1, "Nakit"): ("cash_position", "reference_code", "reference_code LIKE 'SENTETIK-NAK-%'"),
    (1, "Teminat Mektupları"): ("finance_instrument", "reference_code", "reference_code LIKE 'SENTETIK-TM-%'"),
    (1, "İpotek"): ("finance_instrument", "reference_code", "reference_code LIKE 'SENTETIK-IP-%'"),
    (1, "Çekler"): ("finance_instrument", "reference_code", "reference_code LIKE 'SENTETIK-CEK-%'"),
    (1, "Senetler"): ("finance_instrument", "reference_code", "reference_code LIKE 'SENTETIK-SEN-%'"),
    (2, "Canlı Maliyet"): ("cost_snapshot", "title", "title LIKE 'SENTETİK canlı maliyet%'"),
    (2, "Fiyatlama Ağacı"): ("price_node", "title", "code LIKE 'SENTETIK-FYT-%'"),
    (3, "Tüm Standartlar (ISO)"): ("quality_standard", "standard_code", "standard_code LIKE 'SENTETIK-ISO-%'"),
    (5, "Akaryakıt"): ("location", "code", "code LIKE 'SENTETIK-LOK-AKA-%'"),
    (5, "GES"): ("location", "code", "code LIKE 'SENTETIK-LOK-GES-%'"),
    (6, "Gerçek Kişi (MERNIS)"): ("party", "title_raw", "title_raw LIKE 'SENTETİK Kişi%'"),
    (6, "Tüzel Kişi (MERSIS)"): ("party", "title_raw", "title_raw LIKE 'SENTETİK Tüzel%' OR title_raw LIKE 'SENTETİK Grup%'"),
    (7, "Kargo"): ("logistics_service", "title", "title LIKE 'SENTETİK kargo%'"),
    (7, "Nakliye"): ("logistics_service", "title", "title LIKE 'SENTETİK nakliye%'"),
    (7, "Navlun"): ("logistics_service", "title", "title LIKE 'SENTETİK navlun%'"),
    (7, "Depo İçi Transfer Operasyonları"): ("logistics_service", "title", "title LIKE 'SENTETİK depo%'"),
    (7, "Satınalma Hizmetleri"): ("logistics_service", "title", "title LIKE 'SENTETİK satınalma%'"),
    (7, "Satış Hizmetleri"): ("logistics_service", "title", "title LIKE 'SENTETİK satış%'"),
    (8, "İthalat"): ("customs_file", "gtip_code", "gtip_code LIKE 'SENTETIK-ITH-%'"),
    (8, "İhracat"): ("customs_file", "gtip_code", "gtip_code LIKE 'SENTETIK-IHR-%'"),
    (9, "ISG"): ("shared_service", "title", "title LIKE 'SENTETİK ISG%'"),
    (9, "Çevre"): ("shared_service", "title", "title LIKE 'SENTETİK CEVRE%'"),
    (9, "Teknoloji"): ("shared_service", "title", "title LIKE 'SENTETİK TEKNOLOJI%'"),
    (9, "Temizlik"): ("shared_service", "title", "title LIKE 'SENTETİK TEMIZLIK%'"),
    (10, "İşe Alım"): ("hr_position", "title", "code LIKE 'SENTETIK-POZ-%'"),
    (10, "Eğitim"): ("training_catalog", "title", "code LIKE 'SENTETIK-EGT-%'"),
    (10, "Rotasyon"): ("rotation_record", "employee_id", "employee_id IN (SELECT e.id FROM hr_employee e JOIN party p ON p.id = e.party_id WHERE p.title_raw LIKE 'SENTETİK Kişi%')"),
    (10, "Bordro"): ("payroll_reference", "reference_code", "reference_code LIKE 'SENTETIK-BRD-%'"),
    (11, "Grup Yönetim/Raporlama Hiyerarşisi"): ("reporting_node", "title", "title LIKE 'SENTETİK rapor düğümü%'"),
    (12, "Ürün Ağacı"): ("bom_header", "title", "title LIKE 'SENTETİK ürün ağacı%'"),
    (12, "Malzeme Kartı"): ("product", "title", "code LIKE 'SENTETIK-MAL-%'"),
    (12, "Rota"): ("routing_header", "title", "code LIKE 'SENTETIK-ROTA-%'"),
    (12, "Ürün Yaşam Döngüsü"): ("product_lifecycle", "product_code", "product_code LIKE 'SENTETIK-MAL-%'"),
    (12, "Duran Varlıklar"): ("fixed_asset", "title", "code LIKE 'SENTETIK-VAR-%'"),
    (13, "Sözleşme Envanteri (Sözleşme Ana Kartı)"): ("contract_card", "code", "code LIKE 'SENTETIK-SOZ-%'"),
    (13, "Taraf Kartı (MERSIS / MERNIS bağlı)"): ("party", "title_raw", "title_raw LIKE 'SENTETİK Taraf%'"),
    (13, "Sözleşme Tipleri ve Şablon Kütüphanesi"): ("contract_template", "title", "code LIKE 'SENTETIK-SBL-%'"),
    (13, "Kritik Tarih Takvimi (yenileme, fesih, ihbar)"): ("contract_critical_date", "kind", "contract_id IN (SELECT id FROM contract_card WHERE code LIKE 'SENTETIK-SOZ-%')"),
    (13, "Yükümlülükler ve Taahhütler (SLA, cezai şart, fiyat)"): ("contract_obligation", "title", "title LIKE 'SENTETİK yükümlülük%'"),
    (13, "Teminat Bağı (teminat mektubu, ipotek)"): ("contract_collateral_link", "contract_id", "contract_id IN (SELECT id FROM contract_card WHERE code LIKE 'SENTETIK-SOZ-%')"),
    (13, "Yetki ve İmza (imza sirküleri, vekaletname)"): ("authority_document", "reference_code", "reference_code LIKE 'SENTETIK-YBL-%'"),
    (13, "Bayilik, Dağıtıcı ve OEM Sözleşmeleri"): ("contract_type", "name_tr", "code LIKE 'SENTETIK-TUR-%'"),
    (13, "Lisans ve İzinler (EPDK, çevre, işletme)"): ("license_permit", "reference_code", "reference_code LIKE 'SENTETIK-LIS-%'"),
    (13, "KVKK Kayıtları (VERBİS, veri işleyen sözleşmeleri)"): ("kvkk_verbis", "registry_ref", "registry_ref LIKE 'SENTETIK-VRB-%'"),
    (13, "Dava, İcra ve Uyuşmazlık Takibi"): ("legal_dispute", "reference_code", "reference_code LIKE 'SENTETIK-DAV-%'"),
    (13, "Marka ve Fikri Mülkiyet"): ("intellectual_property", "title", "registry_ref LIKE 'SENTETIK-FKR-%'"),
}


def _markalar() -> None:
    for ad in ("Tuvtürk", "Shell", "Total", "BYD", "Jaecco", "FIAT", "Jeep", "Alfa Romeo", "Opel", "Citroen", "DS", "Peugeot"):
        _DENEME[(4, ad)] = ("brand", "name", f"name LIKE 'SENTETİK {ad} %'")


_markalar()

# Gerçek kayıt süzgeci: öğenin gerçek kayıtları hangi tür alanıyla ayrılır. Yazılmayan öğe tablonun tümüdür.
_TUR = {
    (1, "Online Tahsilat"): "kind = 'ONLINE'",
    (1, "DBS"): "kind = 'DBS'",
    (1, "POSlar"): "kind = 'POS'",
    (1, "Teminat Mektupları"): "kind = 'TEMINAT_MEKTUBU'",
    (1, "İpotek"): "kind = 'IPOTEK'",
    (1, "Çekler"): "kind = 'CEK'",
    (1, "Senetler"): "kind = 'SENET'",
    (4, "Tuvtürk"): "(name ILIKE '%tuvt%' OR name ILIKE '%TÜVTÜRK%')",
    (5, "Akaryakıt"): "location_kind = 'AKARYAKIT'",
    (5, "GES"): "location_kind = 'GES'",
    (6, "Gerçek Kişi (MERNIS)"): "party_type = 'GERCEK'",
    (6, "Tüzel Kişi (MERSIS)"): "party_type = 'TUZEL'",
    (7, "Kargo"): "kind = 'KARGO'",
    (7, "Nakliye"): "kind = 'NAKLIYE'",
    (7, "Navlun"): "kind = 'NAVLUN'",
    (7, "Depo İçi Transfer Operasyonları"): "kind = 'DEPO_ICI'",
    (7, "Satınalma Hizmetleri"): "kind = 'SATINALMA'",
    (7, "Satış Hizmetleri"): "kind = 'SATIS'",
    (8, "İthalat"): "direction = 'ITHALAT'",
    (8, "İhracat"): "direction = 'IHRACAT'",
    (9, "ISG"): "kind = 'ISG'",
    (9, "Çevre"): "kind = 'CEVRE'",
    (9, "Teknoloji"): "kind = 'TEKNOLOJI'",
    (9, "Temizlik"): "kind = 'TEMIZLIK'",
    (13, "Taraf Kartı (MERSIS / MERNIS bağlı)"): (
        "id IN (SELECT unnest(ARRAY[party_a, party_b, karsi_taraf_id, company_party_id]) FROM contract_card)"
    ),
}
for _ad in ("Shell", "Total", "BYD", "Jaecco", "FIAT", "Jeep", "Alfa Romeo", "Opel", "Citroen", "Peugeot"):
    _TUR[(4, _ad)] = f"name ILIKE '%{_ad}%'"
_TUR[(4, "DS")] = "(name ILIKE 'DS %' OR name = 'DS' OR name ILIKE '% DS %')"


def _deneme_disi(tablo: str, deneme: str) -> str:
    """Deneme kaydını dışarıda bırakan koşul: ad süzgeci ve deneme kayıt defteri (sentetik_kayit)."""
    kimlik = _kimlik(tablo)
    return (
        f"NOT COALESCE(({deneme}), false) AND NOT EXISTS "
        f"(SELECT 1 FROM sentetik_kayit sk WHERE sk.tablo = '{tablo}' AND sk.kimlik = {tablo}.{kimlik})"
    )


def _suzgec_kur() -> dict:
    sonuc = {}
    for anahtar, (tablo, sutun, deneme) in _DENEME.items():
        tur = _TUR.get(anahtar, "true")
        ad_disi = f"COALESCE(CAST({sutun} AS text), '') NOT LIKE 'SENTET%'"
        sonuc[anahtar] = (tablo, sutun, f"({tur}) AND {ad_disi} AND {_deneme_disi(tablo, deneme)}")
    return sonuc


def _nexus_ozet(request: Request) -> tuple[list, list]:
    from mdorm.ui.routes import _session

    try:
        with _session(request) as session:
            partiler = session.execute(
                text("SELECT id, durum, satir_sayisi FROM nexus_parti ORDER BY olusturma DESC LIMIT 20")
            ).mappings().all()
            from mdorm.nexus_maske import ekran

            kuyruk = session.execute(
                text(
                    """
                    SELECT gorunen, durum, saglama FROM nexus_satir
                     WHERE durum = 'inceleme_bekliyor'
                     ORDER BY id
                     LIMIT 50
                    """
                )
            ).mappings().all()
    except Exception:
        return [], []
    guvenli = []
    for satir in kuyruk:
        kayit = dict(satir)
        kayit["gorunen"] = ekran(kayit.get("gorunen") or "")
        kayit["durum"] = ekran(kayit.get("durum") or "")
        kayit["saglama"] = ekran(kayit.get("saglama") or "")
        guvenli.append(kayit)
    return [dict(satir) for satir in partiler], guvenli


def kaydet(router) -> None:
    @router.get("/anaveri", response_class=HTMLResponse)
    def anaveri_kok(request: Request):
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        alanlar = []
        if principal.can_read_business():
            with _session(request) as session:
                clm_adet = _clm_adet(request, session, principal)
                for sira, ad in _alan_adlari():
                    adet = _alan_adet(session, principal, sira)
                    alan = {"sira": sira, "ad": ad, "adet": adet}
                    if sira == 13 and clm_adet:
                        alan["adet"] = adet + clm_adet
                        alan["not"] = f"{clm_adet} sözleşme BP-CLM'den salt okunur"
                    alanlar.append(alan)
        partiler, kuyruk = _nexus_ozet(request)
        return templates.TemplateResponse(
            request,
            "anaveri.html",
            _ctx(request, alanlar=alanlar, bos=not principal.can_read_business(), nexus_partiler=partiler, nexus_kuyruk=kuyruk),
        )

    @router.get("/anaveri/{sira}", response_class=HTMLResponse)
    def anaveri_alan(request: Request, sira: int):
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        ogeler = [satir for satir in planla() if satir["sira"] == sira]
        if not ogeler:
            return RedirectResponse("/anaveri", status_code=303)
        sayilar = []
        aktarilan = None
        tasarim = None
        teknik_sayi = 0
        if principal.can_read_business():
            with _session(request) as session:
                for indeks, satir in enumerate(ogeler):
                    tablo, _sutun, suzgec = _SUZGEC[(sira, satir["oge"])]
                    sayilar.append({**satir, "indeks": indeks, "kayit": _say(session, principal, tablo, suzgec)})
                if sira == 12:
                    aktarilan = _uretim_aktarilan(session, principal)
                    from mdorm import urun_teknik

                    teknik_sayi = urun_teknik.sayi(session)
                elif sira == 1:
                    aktarilan = _finans_aktarilan(session, principal)
                elif sira == 2:
                    from mdorm import maliyet_tasarim

                    tasarim = maliyet_tasarim.oge_sayilari(session)
        return templates.TemplateResponse(
            request, "anaveri_alan.html",
            _ctx(request, alan=ogeler[0]["alan"], sira=sira, ogeler=sayilar, bos=not principal.can_read_business(), aktarilan=aktarilan, tasarim=tasarim, teknik_sayi=teknik_sayi),
        )

    @router.get("/maliyet-tasarim", response_class=HTMLResponse)
    def maliyet_tasarim_sayfa(request: Request):
        """Maliyet tasarımı kataloğu (not 71). Kapsam süzgeci yoktur: firma ve kişi verisi taşımaz,
        yalnız yapı tanımıdır; ana veri okuyabilen her rol görür."""
        from mdorm import maliyet_tasarim
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        gruplar = []
        if principal.can_read_business():
            with _session(request) as session:
                gruplar = maliyet_tasarim.gruplar(session)
        return templates.TemplateResponse(
            request, "maliyet_tasarim.html", _ctx(request, gruplar=gruplar, bos=not principal.can_read_business())
        )

    @router.get("/urun-teknik", response_class=HTMLResponse)
    def urun_teknik_sayfa(request: Request):
        """Ürün teknik bilgisi. Kişi verisi taşımaz; ana veri okuyabilen her rol görür."""
        from mdorm import urun_teknik
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        urunler = []
        if principal.can_read_business():
            with _session(request) as session:
                urunler = urun_teknik.urunler(session)
        return templates.TemplateResponse(
            request, "urun_teknik.html", _ctx(request, urunler=urunler, bos=not principal.can_read_business())
        )

    @router.get("/anaveri/{sira}/{indeks}", response_class=HTMLResponse)
    def anaveri_liste(request: Request, sira: int, indeks: int, q: str = "", sayfa: int = 1):
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        secim = _sec(sira, indeks)
        if secim is None or not principal.can_read_business():
            return RedirectResponse("/anaveri", status_code=303)
        _tablo, sutun, suzgec, oge = secim
        sayfa = max(1, sayfa)
        with _session(request) as session:
            kayitlar, toplam = _liste(session, principal, secim, q, sayfa)
        return templates.TemplateResponse(
            request,
            "anaveri_liste.html",
            _ctx(request, sira=sira, indeks=indeks, oge=oge, sutun=sutun, kayitlar=kayitlar, q=q, sayfa=sayfa, toplam=toplam, sayfa_boyu=_SAYFA),
        )

    @router.get("/anaveri/{sira}/{indeks}/{row_id}", response_class=HTMLResponse)
    def anaveri_detay(request: Request, sira: int, indeks: int, row_id: str):
        from mdorm.ui.routes import _ctx, _principal, _session, templates

        principal = _principal(request)
        if principal is None:
            return RedirectResponse("/giris", status_code=303)
        secim = _sec(sira, indeks)
        if secim is None or not principal.can_read_business():
            return RedirectResponse("/anaveri", status_code=303)
        tablo, _sutun, suzgec, oge = secim
        with _session(request) as session:
            row = session.execute(text(f"SELECT * FROM {tablo} WHERE id = :id AND ({suzgec})" if _kimlik(tablo) == "id" else f"SELECT * FROM {tablo} WHERE code = :id AND ({suzgec})"), {"id": row_id}).mappings().one_or_none()
            if row is None or not _gorunur(session, principal, tablo, dict(row)):
                return RedirectResponse(f"/anaveri/{sira}/{indeks}", status_code=303)
            if tablo == "party":
                from mdorm.domain import record_access
                from mdorm.party import party_as_of, utcnow
                from mdorm.present import present_party

                snapshot = party_as_of(session, row_id, None)
                if snapshot is None or not _gorunur(session, principal, tablo, snapshot.get("party") or {}):
                    return RedirectResponse(f"/anaveri/{sira}/{indeks}", status_code=303)
                view = present_party(snapshot, principal)
                if view.get("erisim_logu"):
                    record_access(session, principal, f"party:{row_id}", bool(view.get("maskelendi")), snapshot, utcnow())
                    session.commit()
                govde = _duz(view["party"])
                govde["kimlikler"] = view["identifiers"]
            else:
                govde = mask_tree(_duz(dict(row)), principal)
        return templates.TemplateResponse(request, "anaveri_detay.html", _ctx(request, sira=sira, indeks=indeks, oge=oge, govde=govde, row_id=row_id))


def _uretim_aktarilan(session, principal):
    """Kaynak sistemden ara tabloya alınan üretim kayıtlarının sayısı. Ara tabloyu yalnız tüm kapsamlı
    ana veri birimi görür; başkasına sayı da gösterilmez."""
    from mdorm import aktarim, aktarim_uretim

    if not aktarim.gorur(principal):
        return None
    from mdorm import uretim_terfi

    sayi = aktarim_uretim.sayilar(session)
    gecen = uretim_terfi.sayilar(session)
    tablo = {"Ürün Ağacı": "bom_header", "Malzeme Kartı": "product", "Rota": "routing_header", "Ürün Yaşam Döngüsü": "product", "Duran Varlıklar": "fixed_asset"}
    return {oge: {**sayi.get(seti, {"toplam": 0, "temiz": 0}), "asil": gecen.get(tablo[oge], 0)} for oge, seti in aktarim_uretim.OGE_SETI.items()}


def _finans_aktarilan(session, principal):
    """Logo'dan ara tabloya alınan finans kayıtları; yalnız tüm kapsamlı ana veri birimi görür."""
    from mdorm import aktarim, aktarim_finans

    if not aktarim.gorur(principal):
        return None
    return aktarim_finans.sayilar(session)


def _alan_adlari() -> list[tuple[int, str]]:
    gorulen = []
    for satir in planla():
        if not gorulen or gorulen[-1][0] != satir["sira"]:
            gorulen.append((satir["sira"], satir["alan"]))
    return gorulen


def _sec(sira: int, indeks: int):
    ogeler = [satir for satir in planla() if satir["sira"] == sira]
    if indeks < 0 or indeks >= len(ogeler):
        return None
    oge = ogeler[indeks]["oge"]
    tablo, sutun, suzgec = _SUZGEC[(sira, oge)]
    return tablo, sutun, suzgec, oge


def _kimlik(tablo: str) -> str:
    return "code" if tablo == "contract_type" else "id"


# Ekranın kullandığı süzgeç: öğenin gerçek kayıtları, deneme kaydı hariç.
_SUZGEC = _suzgec_kur()


def _sutunlar(session, tablo: str) -> set[str]:
    return {
        str(ad)
        for ad in session.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t"),
            {"t": tablo},
        ).scalars()
    }


def _kapsamli(session, tablo: str) -> bool:
    return {"scope_sektor", "scope_firma"} <= _sutunlar(session, tablo)


def _kapsam(session, principal, tablo: str) -> tuple[str, dict]:
    if not _kapsamli(session, tablo):
        return "", {}
    from mdorm.scope import scope_sql

    return scope_sql(principal, "scope_sektor", "scope_firma")


def _say(session, principal, tablo: str, suzgec: str) -> int:
    ek, params = _kapsam(session, principal, tablo)
    where = suzgec if not ek else f"({suzgec}) AND ({ek})"
    if tablo != "party" and not _kapsamli(session, tablo):
        return int(session.execute(text(f"SELECT count(*) FROM {tablo} WHERE {where}"), params).scalar() or 0)
    # Gerçek iş ortağı on binlerce satırdır: yalnız kapsam sütunları okunur, görünürlük satır satır denetlenir.
    rows = session.execute(text(f"SELECT scope_sektor, scope_firma FROM {tablo} WHERE {where}"), params).mappings().all()
    return sum(1 for row in rows if _gorunur(session, principal, tablo, dict(row)))


def _clm_adet(request: Request, session, principal) -> int:
    """Hukuk alanına BP-CLM sözleşmeleri eklenir; CLM yoksa 0."""
    from mdorm import clm_okuma

    try:
        con = clm_okuma.baglan(request.app.state.settings.clm_db_path)
    except Exception:
        return 0
    try:
        return int(clm_okuma.liste(con, session, principal)["ozet"]["gorunen"])
    except Exception:
        return 0
    finally:
        con.close()


def _alan_adet(session, principal, sira: int) -> int:
    toplam = 0
    for tablo in _TABLO[sira]:
        ek, params = _kapsam(session, principal, tablo)
        denemeler = [suzgec for t, _s, suzgec in _DENEME.values() if t == tablo]
        kosul = _deneme_disi(tablo, " OR ".join(f"({d})" for d in denemeler) if denemeler else "false")
        sql = f"SELECT * FROM {tablo} WHERE {kosul}" + (f" AND ({ek})" if ek else "")
        rows = session.execute(text(sql), params).mappings().all()
        toplam += sum(1 for row in rows if _gorunur(session, principal, tablo, dict(row)))
    return toplam


def _gorunur(session, principal, tablo: str, row: dict) -> bool:
    if tablo == "party":
        return can_see(principal, row.get("scope_sektor"), row.get("scope_firma"))
    if "scope_sektor" in row or "scope_firma" in row:
        return can_see(principal, row.get("scope_sektor"), row.get("scope_firma"))
    return True


def _liste(session, principal, secim, q: str, sayfa: int):
    tablo, sutun, suzgec, _oge = secim
    ek, params = _kapsam(session, principal, tablo)
    where = [f"({suzgec})"]
    if ek:
        where.append(f"({ek})")
    if q.strip():
        where.append(f"CAST({sutun} AS text) ILIKE :q")
        params["q"] = f"%{q.strip()}%"
    kimlik = _kimlik(tablo)
    var = _sutunlar(session, tablo)
    secilen = [ad for ad in dict.fromkeys((kimlik, sutun, "status", "party_type", "scope_sektor", "scope_firma")) if ad in var]
    rows = session.execute(
        text(f"SELECT {', '.join(secilen)} FROM {tablo} WHERE {' AND '.join(where)} ORDER BY {sutun}"), params
    ).mappings().all()
    gorunen = [row for row in rows if _gorunur(session, principal, tablo, dict(row))]
    bas = (sayfa - 1) * _SAYFA
    dilim = gorunen[bas:bas + _SAYFA]
    kayitlar = []
    for row in dilim:
        govde = mask_tree(_duz(dict(row)), principal)
        metin = str(govde.get(sutun) or "")
        if tablo == "party" and row.get("party_type") == "GERCEK" and not principal.has("KVKK_SORUMLUSU"):
            from mdorm.present import mask

            metin = mask(str(row.get(sutun) or "")) or ""
        kayitlar.append({"id": govde.get(kimlik), "ad": metin, "durum": govde.get("status") or ""})
    return kayitlar, len(gorunen)


def _duz(row: dict) -> dict:
    temiz = {}
    for anahtar, deger in row.items():
        if hasattr(deger, "isoformat"):
            temiz[anahtar] = deger.isoformat()
        else:
            temiz[anahtar] = deger
    return temiz
