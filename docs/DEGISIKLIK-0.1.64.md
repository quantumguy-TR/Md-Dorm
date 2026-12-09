# MDORM 0.1.64.dev0 değişiklik notu

0.1.63 incelemesi geçti. İki orta bulgu canlı geçişten önce kapanır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Test-MdrmReparseChain` tek tanımdır ve yeniden ayrıştırma noktasında istisna fırlatır. Boolean gölge kalkmıştır. `uygulama_portu` 8000, 55432, PostgreSQL portu ve geçersiz portu sessizce 8741 yapmaz. 8741 yalnız açık canlı yükseltmede seçilir. İzole prova 8741'i reddeder. Manifesto BOM'suz yazılır ve `utf-8-sig` ile okunur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 257 geçti, 0 kaldı, 4 atlandı, 261 toplandı. Atlananlar RabbitMQ laboratuvarı ve bu konakta PowerShell olmadığı için betik testleridir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
