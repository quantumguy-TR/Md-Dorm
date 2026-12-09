# MDORM 0.1.117.dev0 değişiklik notu

Head `0043_olay_izleme`. Katalog sayıları değişmedi. Yayımlanmış göç baytları durur.

- Taraf yaşamı `aday`, `dogrulanmamis_aday`, `aktif`, `askida`, `pasif`. Aktiflik CLM altın aday onayındadır.
- Teklif serbesttir. Cari kart, fatura ve ödeme `aktif` olmadan kapanır. İstisna eşik verisidir ve dört göz ister.
- Koyuncu Global ID şirket kodu alt kayıtlarıyla durur. IBAN yanıtta maskelidir. VKN ve TCKN tekilleştirmesi aynı kimliği kullanır.
- Veri Yönetimi kuyruğu üstlenme, birleştirme, red ve bölme yapar. Birleştirme dört gözdür.
- Olay kutusu CloudEvents 1.0 üretir. Webhook, izleme ve doğrulama sağlayıcısı varsayılan kapalıdır.
