# MDORM 0.1.164.dev0 değişiklikleri

Göç yok (baş `0079_sicil_kart`).

- Sözleşmeler sekmesi BP-CLM sözleşmelerini salt okunur listeler (`mdorm/clm_okuma.py`): numara (BP-CLM'ye bağlantı), başlık, tür, durum, tarihler, taraflar, MD-DORM iş ortağı bağı, "rol teyit bekliyor" işareti; arama ve "yalnız bağlı olanlar" süzgeci. Eski MD-DORM sözleşme kartı taslakları aynı sayfanın altında kalır.
- BP-CLM veritabanı `mode=ro` ve `PRAGMA query_only` ile açılır; MD-DORM BP-CLM'ye yazmaz. Yol `MDORM_CLM_DB_PATH`; verilmezse Windows'ta `C:\BPCLM\bp-clm\data\bpclm.db` denenir.
- Görünürlük: grup geneli kapsamı olan herkes tüm sözleşmeleri, diğerleri yalnız tarafı kendi kapsamındaki bir iş ortağına bağlı sözleşmeleri görür. Gerçek kişi taraf adı maskesiz görme yetkisi olmadan gösterilmez.
- Ana veri ekranında Hukuk kutusu BP-CLM sözleşmelerini sayıya katar; ekran açıklaması ve üst uyarı metni güncellendi ("BPCLM üzerine kurulmamıştır" kalktı).
