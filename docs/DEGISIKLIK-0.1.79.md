# MDORM 0.1.79.dev0 değişiklik notu

DEV içindir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Canlı Apivom çağrısı yoktur. Head `0023_clm_dogrulama` olur. `official_proof` kilitli kalır.

Kaplama döngüsü `$plan.ToArray()` kullanır. PowerShell 5.1 ve pwsh 7'de `@($plan)` `Argument types do not match` üretiyordu (issue 27558). Dosya geri alması `Kaplama dosyalari ESIT` der. `Geri alma ESIT` yalnız veritabanı ve dosya doğrulandıktan sonra son satırdır. `Yukselt-Canli` bu son satıra bakar. Veritabanı `KALDI` ise 0.1.3 başlatılmaz.

Doğrulama `POST` ucu dört göz izin listesindedir: kanıt ekler, altın kartı değiştirmez, sapma ayrı görev açar. `0022` ve `0023` göç içi `GRANT`/`REVOKE` taşır. Kanıt tabloları salt eklenir. `no_delete` ve `no_truncate` tetikleri vardır.

Ücretli taze çağrıların hepsi günlük bütçeye yazılır. Önbellek ve bulunamayan kayıt yazılmaz. Anahtar varken taşıma yoksa sözleşme `HATA` döner ve denetlenir. Prova kancaları gerçek kurulum portuna bakar; port bilinmiyorsa uygulanmaz.

Anahtar dosyası `0644` ile açılmaz. Ayar temsili anahtarı göstermez. Okuyucu ile doğrulayıcı aynı belirteci paylaşamaz.

## Bu konaktaki test

pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. Tam pytest çıkış 0: 328 geçti, 0 kaldı, 0 hata, 1 atlandı, 329 toplandı. Tek atlama RabbitMQ laboratuvarıdır (`tests/test_rabbit_lab.py`). Atlama geçti sayılmaz.
