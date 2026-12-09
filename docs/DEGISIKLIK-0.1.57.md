# MDORM 0.1.57.dev0 değişiklik notu

0.1.56 kapsam incelemesinin kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Göç `0021_lokasyon` ekler. Canlı komut sırası 0.1.56 ile aynıdır.

`GET /alanlar` lokasyon ve organizasyon listesine principal verir. Arayüz listeleri API ile aynı kapsam süzgecinden geçer. Lokasyon ve organizasyon `scope_sektor` / `scope_firma` taşır. Yeni kayıt tek sektör/firma çiftinden ya da bağlı tarafın kapsamından damgalanır. Müşteri paketi ve DSAR gecikmesi taraf kapsamını, karar izi `input.context` sektör/firma çiftini kullanır. Kapsamı olmayan iz veya tarafsız DSAR yalnız `tum` / `tum` görür. Çapraz kapsam başkasının lokasyonunu görmez ve onaylayamaz. Kapsam taraması HTML GET sayfalarını da yürür. Sözlük, sağlık, belge ve kimlik formları kiracı kaydı taşımadığı için allowlist'tedir.

Hesap oluşturma JSON'u `gecici` döndürmez. Parola sıfırlamadaki gibi tek kullanımlık `bilet` döner. HSTS `max-age=31536000; includeSubDomains` olur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 235 geçti, 0 kaldı, 4 atlandı. Toplam 239. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
