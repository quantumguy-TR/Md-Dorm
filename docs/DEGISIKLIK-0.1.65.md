# MDORM 0.1.65.dev0 değişiklik notu

0.1.64 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Read-MdrmKeyBytes` anahtar gövdesini `[switch]$Ham` ile aynı ada yazmaz. `Test-MdrmReparseChain` dosyadan köke her bileşene bakar ve istisna fırlatır. `replace_private` aynı zinciri uygular. Yeni canlı yedek alınmadan ve `-Dogrula` `ACILDI` demeden yükseltme başlamaz. Geri alma bu yeni yedeği kullanır. 13 Kasım dökümü STAGE 32 ham bayt anahtarla açılmaz; CANLI 64 hex anahtar dosyasıyla açılır. İçerik yazılmaz. Kaplama manifesto sürümünü paket sürümüne çeker, BOM'suz yazar ve test dosyalarını da kopyalar. `canli` alanı yoksa yerinde plan kapanır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 259 geçti, 0 kaldı, 4 atlandı, 263 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
