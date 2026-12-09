# MDORM 0.1.66.dev0 değişiklik notu

0.1.65 Windows provasında geri alma kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Otomatik geri alma, yükseltmenin kullandığı anahtar yolunu boşaltmaz. Canlı yükseltme ve geri alma örtük anahtar yolunu reddeder. Yedek tam yolunu ve SHA-256 değerini yazar; dizin taranıp en yeni dosya seçilmez. Özet uyuşmazsa sonuç `KALDI` olur. Anahtar çözme ve `pg_restore` zaman aşımıyla kapanır. Kaplama geri alınıp veritabanı bitmezse `-Kurtar` yolu yazılır. Resmî betikler kurulum `.venv` python'unu kullanır. `cryptography` yoksa bağımlılık hatası basılır. Durdurma pin'i `py -3.12 -P` olarak kalır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 266 geçti, 0 kaldı, 4 atlandı, 270 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
