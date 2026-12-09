# MDORM 0.1.76.dev0 değişiklik notu

0.1.75 bağımsız incelemesi geçti. Bir orta bulgu kaldı. Windows provası kaldı: sağlık 20 saniyede yarıştı, birleşik kökte `Durdur` süreç planını okuyamadı, `Prova-Pytest` 92 testi boş `mdorm_test` yüzünden bıraktı ve özeti yazmadı. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Head `0021_lokasyon` durur.

Sağlık beklemesi varsayılan 120 saniyedir. `run\app.pid` ölürse bekleme hemen biter. Adres, manifesto dinlemesi varsa odur.

Birleşik kökte paket dizininden çağrılan `Durdur` da `Resolve-MdrmUpgradeSplit` kullanır. API yalnız ve `-IncludePostgres` çalışır. Onaylı satırlar `-YerindePaket` taşır. Dinleme `127.0.0.1` veya somut bir LAN adresi olabilir. Adresi yazılmayan kayıt durur. `0.0.0.0` kabul edilmez. Kimlik PID, komut, yol ve başlangıç zamanıdır. Plan metni varsa çıkış kodu 2 olsa da mesaj yazılır.

`Prova-Pytest -Calistir` `mdorm_test` yoksa onu açar. Pytest özeti ve çıkış kodu yazılır. Parola yazdırılmaz. 92 hatanın nedeni şeması olmayan test veritabanıydı; `test_yapilandirma_fail_closed` bu yüzden geçiyordu.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests` iki bölümde koştu, ikisi de çıkış 0. Bölüm A: 73 geçti, 1 atlandı, 74 toplandı. Bölüm B: 220 geçti, 10 atlandı, 230 toplandı. Araç özeti üretildikten sonra pin testleri: `test_dis_stage` ve `test_kurulu_kokte_arac_ozeti_kopyalanir` geçti; `test_launch_port` ve `test_pinned_pipeline` PATH'te pwsh olmadığı için atlandı. Birleşik: 295 geçti, 0 kaldı, 9 atlandı, 304 toplandı. Atlananlar beş göç URL'si, RabbitMQ, üç PATH pwsh betiğidir. Atlama geçti sayılmaz. 77/77 matrisi ve dört göz taraması geçti.
