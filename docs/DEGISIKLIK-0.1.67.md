# MDORM 0.1.67.dev0 değişiklik notu

0.1.66 Windows provası kaldı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

`Invoke-MdrmByteProcess` artık tek bir bayt dizisi döndürür. `.Wait` sonucu boruya sızmaz. Yedek, doğrulama, yükseltme ve geri alma bu yüzden 32 baytlık anahtarı okur. Değer döndüren .NET çağrıları statik taranır. Betikler bu konakta PowerShell 7 ile de koşulur. Windows ACL ve junction ayrıcalığı yoksa test açık nedenle atlanır. Araç özeti kaplamayla kuruluma kopyalanır. PostgreSQL `-IncludePostgres` ile durur. Zaman aşımı `-ZamanAsimiSaniye` ile verilir; varsayılan 180 saniye küçük DEV dökümü içindir. Boş anahtar örtük yola düşmez. JSON atomik ve yeniden ayrıştırma kontrollü yazılır. Sertifika kurulum `.venv` python'unu kullanır.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 275 geçti, 0 kaldı, 4 atlandı, 279 toplandı. Atlananlar RabbitMQ laboratuvarı ve PATH üzerinde `pwsh` arayan eski betik testleridir. Ayrı olarak pwsh 7.4.6 ile 4 test gerçekten koştu: bayt dönüşü, `-Dogrula` ve anahtar okuma, pg sarmalayıcısı, zaman aşımı. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
