# MDORM 0.1.56.dev0 değişiklik notu

0.1.54 kapsam incelemesinin kapanışıdır. 0.1.55 yalnız ACL düzeltmesiydi. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Canlı komut sırası 0.1.55 ile aynıdır.

Boş kapsam hiçbir onay görevini görmez. Atanmış olmak kapsamı aşmaz. Karar, `/onayla` ve yaşam döngüsü geçişi aynı kapsam kapısından 404 döner. `GET /v1/anaveri/malzeme` ve diğer ana veri listeleri, tekil okumalar ve lokasyon listesi kapsama göre süzülür. SIEM aktarımını yalnız BT ve `tum`/`tum` denetim görür. CLI ikinci BT hesabını hata olursa geri alır. Hukuk kapsamı sektör ve firma çiftini çaprazlamaz. Akran BT yöneticisinin rolü değişmez. Geçici parola bir kez okunur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 234 geçti, 0 kaldı, 4 atlandı. Toplam 238. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
