# MDORM 0.1.61.dev0 değişiklik notu

0.1.60 incelemesi geçti. Canlı geçişte kalan orta bulguların kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Geri alma yalnız kod kaplaması veya göç başladıktan sonra çalışır. Sonuç `ESIT` ise 0.1.3 resmi başlatma yoluyla 8741'de açılır ve sağlık `0.1.3.dev0` döner. Sonuç `KALDI` ise hiçbir süreç başlatılmaz. `-Kurtar` notta ayrı komuttur. Göçten önceki hata canlı 0.1.3'ü geri almaz. Durdurulduysa yeniden başlatılır, dinliyorsa dokunulmaz.

Yedek anahtarı dosya ACL'i sahip ve SYSTEM değilse okunmaz. Değer stdin ile gider, süreç ortamına yazılmaz. `replace_private` sembolik bağ ve yeniden ayrıştırma noktasını reddeder. Dosya başka hesabınsa yazılmaz. İkinci `ilk-yonetici` dosyaya ve hesaba dokunmadan reddeder ve sıfırlama yolunu yazar. Durdurma 3884'e ek olarak 8000 dinleyicisini ve `C:\BPCLM` altını korur. Yalnız kurulum ağacındaki kayıtlı PID durdurulur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 249 geçti, 0 kaldı, 4 atlandı, 253 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
