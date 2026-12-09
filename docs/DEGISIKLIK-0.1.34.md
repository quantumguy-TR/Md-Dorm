# MDORM 0.1.34.dev0 değişiklik notu

0.1.33 paketinin (`b910f29aff2a573842b58168535b48ca6f73186761ee0159f5d1a4c18c468eda`) Windows provasında kalan üç hatayı kapatır. Göç dosyaları 0001–0010 aynıdır. `tool_pin`, `app.launch` ve `mdorm_guard` gevşetilmedi. Üretim, UAT ve 86 madde kabulü değildir. Bu koşu Windows PowerShell 5.1 provası değildir.

## Kök neden ve düzeltme

1. İzole prova API'si yalnız kopyaya bağlanır. `pg_restore --no-privileges` tablo yetkisini düşürür. Kopya zaten baştaysa Alembic 0010 gövdesini yeniden çalıştırmaz. `deploy/sql/02_grant_app.sql` de `contract_document`, `field_decision` ve 0004–0009 tablolarını vermiyordu. `mdorm_app` yüklemede 500 alıyordu. Yetki listesi artık bu dosyanın gövdesindedir ve başa kadar olan tabloları, 0010 dahil, en dar haliyle tekrarlar. `Goc-MDORM.ps1` aynı dosyayı göçten sonra, başta olsa da, çalıştırır. Elle `GRANT` yoktur. `DELETE` verilmez. `contract_document` üzerinde yalnız `text_layer`, `page_count`, `ocr_status` güncellenir. `serve` açılmadan `grant_preflight` eksik yetkiyi `GRANT_EKSIK` ile kapatır. Test, baştaki `mdorm_restore_g134` kopyasında yetkiyi düşürüp aynı SQL dosyasını `klon` kipi ile uygular; ardından yükleme 200, ayrıştırma 200, öneri 200, PDF 200 ve `Range` 206 olur.

2. `test_pypdf_ozeti_ayri_dosyada` tekerleği `Path("/tmp/mdorm-pypdf-wheel")` altına yazıyordu. Windows bunu `\tmp\...` sanıp dizini bulamıyordu. İndirme artık `tmp_path` altındadır. `test_bozuk_ve_sinirli_pdf` Windows'ta `MdormError` yükseltmedi: `spawn` alt süreci üst süreçteki `MAX_TEXT` monkeypatch'ini görmez. Sayfa ve metin sınırları alt sürece argüman olarak gider. İkisi de bu Linux koşusunda geçti. Windows'ta yeniden ölçülmedi.

3. Altı pg laboratuvar testi Windows'ta uzun `unix_socket_directories` yüzünden açılışta düşüyordu (`107` bayt). Windows'ta ayar `unix_socket_directories = ''` olur ve dinleme yalnız `127.0.0.1` TCP'dir. POSIX'te soket dizini `/tmp` altında kısa tutulur (80 baytın altı). Testler atlanmaz; initdb yoksa mevcut açık atlama metni durur ve geçti sayılmaz. Bu Linux koşusunda initdb vardı ve bu testler çalıştı.

## Ek

- Boş kapsamlı `POZ-HUKUK-01` hiçbir kiracıyı görmez. Kuyruk ve sözleşme listesi boştur. `POZ-HUKUK-702` yalnız 702 ve sektör 04 kesişimini görür.
- `Kur-MDORM.ps1`, `requirements.lock` kurulumundan sonra `deploy/pypdf.sha256` ile tekerlek özetini karşılaştırır. Uyuşmazsa kurulum durur. Kilit dosyasına tek satır `--hash` konmaz. Dosya kaplama listesindedir. Betik PATH, güvenlik duvarı ve hizmet değiştirmez. PowerShell 5.1'de bu adım koşulmadı.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 166 geçti, 0 kaldı, 4 atlandı. Toplam 170.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: `pika` uygulama kilidinde yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok.

## Windows'ta hâlâ prova isteyenler

- Goc ile baştaki kopyada `02_grant_app.sql` sonrası yükleme, ayrıştırma, öneri ve PDF `Range` 206. Yetki düşürülünce `serve` ön kontrolünün `GRANT_EKSIK` vermesi.
- `test_bozuk_ve_sinirli_pdf` ve `test_pypdf_ozeti_ayri_dosyada` PowerShell 5.1'de.
- Altı pg laboratuvar testi: `test_sorgu_dbname_yanlis_kume_yazmaz`, `test_dar_sahip_alembic_dogru_yazar_yanlis_hedef_yazmaz`, `test_kaynak_mdorm_dev_yalniz_kopyayi_head_yapar`, `test_secilen_kopyada_app_connect_kaynak_acl_ayni`, `test_createdb_owner_42501_ve_oturumlu_drop_55006`, `test_sandbox_mevcut_kume_yanlis_kok_yazmaz`.
- `Kur-MDORM.ps1` içindeki pypdf özet adımı.
- Boş kapsamlı hukukun kiracı görmemesi.
- Tam `pytest` ve canlı 0.1.3 süreçlerine dokunulmadığı. Aday 18726 temizliği operatör adımıdır.
