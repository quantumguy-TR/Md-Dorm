# MDORM 0.1.184.dev0 değişiklikleri

- Yeni komut `mdorm sicil kyb-rapor-yukle --party-id <id> --klasor <klasör> [--kuru] [--risk]` (30.12.2026 kullanıcı isteği, Sunteks Dokuma).
  Sunucuda önceden çekilip saklanan fraud.com KYB Radar ücretli rapor dosyalarını (`ara.json`, `sirket.json`, `ubo.json`, `ag.json`)
  okur ve `party_sicil` satırı olarak yazar (kaynak KYB_RADAR_ARAMA, kart RAPOR). API'ye istek atmaz, kontör harcamaz.
- Yazılanlar: sicil no, açık adres, ilçe, durum, sermaye, şubeler, yönetim/temsilciler (görev, başlangıç, müşterek temsil, TTSG ilan no),
  süren risk bayrakları (aşama, ilk/son ilan tarihi, olay sayısı ve dayanak ilan no açıklamada; "talep" aşamasında karar tarihi boş),
  gerçek faydalanıcı özeti (`ortaklik_notu`) ve ham yanıtların tamamı (gerçek faydalanıcı zinciri ve bağlantı ağı dahil).
- VKN ya da MERSİS uyuşmazsa hiçbir şey yazılmaz. Altın kayıt değişmez; risk kuralları yalnız öneri üretir.
- KYB ekranı ve iş ortağı kutusu son KYB satırını okur; rapor satırı arama sonucunu da taşıdığı için bant ve bayrak aynı görünür.
- Yanıt yapısı düzeltmesi (30.12.2026, ZBAMM Teknoloji raporuyla bulundu): `/v1/sirket` yanıtında künye ve adres `company`
  içinde; `status`, `group`, `founding`, `management`, `shareholders`, `branches`, `risk_flags`, `data_date` üst düzeyde.
  Açık adres `company.address.address`; `founding.legal_form` → şirket türü, `founding.founding_date` → kuruluş tescil tarihi,
  `founding.nace_code` → ana faaliyet ve NACE kodları, `founding.nace_description` → amaç ve konu, `founding.tax_office` →
  vergi dairesi; ortaklar pay yüzdesi, pay tutarı, tescil tarihi ve TTSG ilan numarasıyla yazılır; şube yoksa şube sayısı
  `group.branch_count` (0). `founding` boş gelebilir (Sunteks raporunda yok); o zaman bu alanlar boş kalır.
- Raporda hiç bulunmayan alanlar boş kalır: ticaret sicil müdürlüğü, firma nevi ve alt grubu, adres kodu (UAVT).
- Yeni komut `mdorm sicil turet [--kuru] [--party-id <id>]` (30.12.2026 kullanıcı: "kontör harcamadan alabileceğimiz tüm verileri alalım").
  API'ye istek atmaz. Son sicil satırı KYB olan kartlarda boş alanları eldeki veriden türetir: şirket türü unvanın tür ekinden
  (LİMİTED ŞİRKETİ / LTD. ŞTİ., ANONİM ŞİRKETİ / A.Ş. / ANONİM ORTAKLIĞI, KOOPERATİFİ, KOLLEKTİF, KOMANDİT, İKTİSADİ İŞLETMESİ;
  belediye ve kamu kurumu gibi tanınmayanlar boş), terkin tescil tarihi yalnız
  durumu KAPANMIS olan şirkette aramanın durum tarihinden. party_sicil eklemeli olduğu için son satır kişi/şerh/şube satırlarıyla
  aynen kopyalanır (kart TURETIM, ham'da `turetim` notu: kaynak satır, kural, "sicil kaydı değildir"). Elle ya da TOBB'dan daha
  yeni satırı olan kart ve bulunamayan kart atlanır; ikinci çalıştırma yeni satır yazmaz. Önce `--kuru` ile sayı ve örnekler görülür.
