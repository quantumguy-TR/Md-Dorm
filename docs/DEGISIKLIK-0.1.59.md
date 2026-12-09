# MDORM 0.1.59.dev0 değişiklik notu

0.1.55 Windows provasının canlı geçişi kilitleyen hatalarının kapanışıdır. 0.1.58 kapsam düzeltmeleri durur. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Yerinde geri alma yedeği boş bir veritabanına açar. `pg_restore --exit-on-error` 0 dönmezse canlı ad değişmez ve 0.1.3 kopyası başlatılmaz. Tablo sayısı, satır sayısı ve tablo özetleri yedekle karşılaştırılır. Sonuç `ESIT` değilse `KALDI` yazılır. Şifresiz döküm iş bitince üzerine yazılıp silinir. Diskte `yerinde-geri.dump` kalmaz.

`Yukselt-Canli.ps1` paket kökünden de çalışır. Canlı klasör `C:\Operator\MDORM-DEV` hem runtime hem PG köküdür. `Resolve-MdrmSplitRoot` eklendi. Taşınabilir PostgreSQL ortam dosyası here-string dışına alındı. Sertifika, verilen her DNS ve IP SAN'ını, FQDN'i ve `127.0.0.1` adresini taşır.

BT kullanıcısı `/onay` ekranında yalnız boş kapsam ve hesap görevini görür. İş kaydı listelenmez ve iş okuma yetkisi açılmaz. `Goc-MDORM.ps1` boş kapsam envanterini prova JSON dosyasının `bos_kapsam` alanına yazar. `Yukselt-Canli.ps1` aynı alanı bu dosyaya ekler.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 243 geçti, 0 kaldı, 4 atlandı. Toplam 247. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti. Gerçek PG'de 0003 yedeği 0021'e yükseltilip geri alındı; tablo ve satır özeti baştaki yedekle `ESIT` çıktı.
