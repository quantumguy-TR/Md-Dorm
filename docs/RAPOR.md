# MDORM sentetik DEV raporu

Tarih: 2026-11-08. Bu çalışma bulut tarafında yapıldı. **BPCLM üzerine kurulmadı.** MDORM-SUNUCU (192.0.2.1) adresine bağlanılmadı. Üretim sunucusuna, canlı Logo veritabanına ve canlı Nexus’a erişilmedi. Dış ileti gönderilmedi. Çekme isteği açılmadı.

## Sonuç

Çalışan dilim: altın kayıt önerisi → ayrı onay → sürümlü aktif kayıt; kural yazarı → ayrı onay → gölge yayın → `decide` ve hash’li iz. Arayüz Türkçedir. Tarayıcıda bu akış 390 piksel genişlikte de geçti.

Kabul matrisi 40a ekte yoktur. **86 maddenin hiçbiri kabul edildi denmez.**

## Sayılar

| Ölçüm | Sonuç |
| --- | --- |
| Pytest | 36 geçti, 0 kaldı |
| İzlenen kimlik | 53 |
| Davranışı test edilen | 13 |
| Kısmi | 10 |
| Fail-closed (değer uydurulmadı) | 4 |
| Bilinçli ret | 1 (MDM-I-017 CLM belgesi kapsam dışı) |
| Metni olmayan atıf | 2 (MDM-N-005, MDM-N-012) |
| Yapılmayan | 23 |
| pip-audit (kilit dosyası) | Bilinen açık bildirilmedi. Bu sızma testi değildir. |
| Yük / canlı entegrasyon | Ölçülmedi, geçmiş sayılmaz |

Test edilen kimlikler: MDM-F-002, MDM-F-010, MDM-F-013, MDM-F-017, MDM-F-020, MDM-F-021, MDM-F-024, MDM-F-031, MDM-F-032, MDM-F-034, MDM-F-035, MDM-N-006, MDM-N-010.

Göç `mdorm_migrate` üzerinde ileri, tabana geri, yeniden ileri alındı. `İSTANBUL` / `istanbul` ICU `tr-TR` ile eşleşir; `ISTANBUL` eşleşmez. Sıra: Ceyhan, Çanakkale, Iğdır, İstanbul, izmir, Samsun, Şanlıurfa.

## Eksik ekler (12.2)

Hepsi yok. Kod üretilmedi:

- Ana Veri Yapısı v2
- 41 / 41a kural kataloğu, 30 olay, 74 KCI
- D8 ve 26 karar tablosu
- Finans Parametre Kataloğu V1.1, BRM-18 ve EWC-18 tam metin
- 12b JVO
- 40a, 40b, 45a, 45b
- 42c ve anonim sözleşme kütüğü
- 59b Logo LDDS
- 67b tuz kod anahtarı

Açılmayan aralıklar: F-025, F-026, I-005…I-007, N-002, N-003.

Adı yazılan ve değeri olmayan parametreler: PRM-MDM-02, PRM-PAY-04, PRM-MDM-04. Katalogda kodu yazılmayan eşiklere kod verilmedi.

## Windows paketi 0.1.3.dev0

`pg_bootstrap` JSON çıktısı cp1252 boruda `UnicodeEncodeError` veriyordu. Makine JSON’u artık yalnız ASCII kaçış kullanır. Türkçe metin ayrışınca geri gelir. Pytest bu yolu `PYTHONIOENCODING=cp1252` ile alt süreçte ölçer. Windows PowerShell 5.1’in kendisi bu oturumda çalıştırılmadı.

## Windows paketi 0.1.2.dev0

0.1.1 kökü dolu olduğu için `Kur-MDORM.ps1 -Apply` yeniden çalıştırılmaz. Düzeltme `Kur-TasinabilirPostgreSQL.ps1` içindedir. Windows PowerShell 5.1, Aralık 2025 güncellemesinden sonra `Invoke-WebRequest` güvenlik sorusu sorar. Etkileşimsiz kipte bu soru okunamaz. İstek `-UseBasicParsing` ile yapılır. TLS doğrulaması kapatılmaz. Hazır ve özeti tutan zip yeniden indirilmez. `incoming` klasörünün var olması hata değildir. `pgdata`, `pgsql` ve sırların üzerine yazılmaz.

## Windows paketi 0.1.1.dev0

`Kur-MDORM.ps1` artık yalnız `C:\TEMP` kabul etmez. `-WorkspaceRoot` verilmezse varsayılan yine `C:\TEMP` kalır. Bu hedef için kök `C:\Operator`, kurulum çocuğu `C:\Operator\MDORM-DEV` olur. `C:\TEMP` ve `C:\MDORM-DEV` bu seçimde reddedilir. Taşınabilir PostgreSQL 16.15-5 EDB arşivi SHA-256 ile doğrulanır, hizmet kurulmaz, SCRAM ve 127.0.0.1 kullanılır. Komutlar `docs/KURULUM-HEDEF.md` içindedir. Hedefte çalıştırılmadı.

## Hedef gözlem

Salt okunur kayıt, kurulum değildir. Ayrıntı `docs/HEDEF-ON-KONTROL.md` ve `docs/PROVISION-WINDOWS.md`.

- Windows Server 2022 Datacenter 10.0.20348, 4 CPU, 16 GiB RAM, C: 199 GiB.
- `py -3.12` Python 3.12.10 ve pip 25.0.1. Uygulama bağımlılığı yalnız `C:\MDORM-DEV\.venv` içine alınacak şekilde yazıldı. Genel PATH ve port 8000’deki `python` süreci değişmez.
- `psql` PATH’te yok ve PostgreSQL adlı hizmet bulunamadı. Bu yokluk kanıtı değildir. PostgreSQL kurulmaz; SQLite’a geçilmez. Proje dizini veya makine hizmeti ayrı onay ister.
- RabbitMQ, Java ve Docker varsayılmaz. Canlı KEO kapalıdır.
- `C:\TEMP` yoktu. Betik onu oluşturmaz.

## Kalan iş paketleri

WP-00 iskeletinin ölçülen kısmı ve WP-02 / WP-05 / WP-06 dilimi var. Kalan: ürün ve organizasyon (WP-04), kalite skoru ve bulanık eşleme (WP-03), DMN ve 12 aylık Logo simülasyonu, sözleşme kartı (WP-07), çalışan KEO / RabbitMQ / Camel (WP-08), Nexus paketi (WP-09), KVKK imha ve UAT (WP-10). Windows betikleri bu oturumda yürütülmedi.

## Güvenlik

Öz inceleme `docs/OZ_INCELEME.md`. Bağımsız inceleme açıktır. YÜKSEK: inceleme ve sızma testi yok, sentetik kimlik kurumsal IdP değil, sahip rolü tetiği kapatabilir, TLS bu DEV sürecinde yok. Uygulama rolünün denetim satırını değiştiremediği test edildi.

## Çalışan adres

[MDORM sentetik DEV](http://127.0.0.1:8741)

Geri döngü, port 8741, ortam DEV. Logo yazma kapalı.
