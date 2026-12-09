# MDORM 0.1.133.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Bağımsız inceleme PASS demeden kabul edilmiş sayılmaz. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0060_sentetik_kimlik`. Head budur. 0001–0057 baytları 0.1.130 ile aynıdır. `0058_up` değişmedi. `0058_down` 0.1.132'deki `mdorm_sentetik_satir` EXECUTE geri almasını korur.

Yükseltmeden önce süper kullanıcı ile bir kez:

```sql
\i deploy/sql/03_yukleyici_rol.sql
```

Bu rol `NOLOGIN`'dir. API süreci `SET ROLE` yapamaz. Parola taşımaz. Rol yoksa `0059` yükseltmesi `mdorm_loader yok` ile geri alınır.

0.1.132'de `temizle --onayla` bu yükseltmeden önce çalıştırılmalıdır. Eski bayrakta satır doğum kimliği yoktur. 0.1.133 bu bayrağı silme izni saymaz. Satır duruyorsa temizlik onu atlar, bayrağını bırakır ve çıkış 3 verir.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-132-1 | Bayrak, satırın değişmez doğum kimliğine, `xmin` ve `ctid` soyuna ve doğum sütunu hariç tüm sütunların özetine bağlanır. Doğum kimliği `AFTER INSERT` ile yazılır ve `BEFORE UPDATE` ile dondurulur. Uygulama rolü bayraklı tablolarda `id`, `code` ve doğal anahtar sütunlarını güncelleyemez (`kimlik yazilamaz`). Parti çocuklarında `party_id`, `id_type`, `id_value`, `country`, `role_type`, `firma_no` ve `sektor` da kilitlidir. Anahtarı değiştirebilen bir rol takası yapsa da gerçek satırın doğum kimliği bayrakla uyuşmaz; `temizle --onayla` o satırı silmez. |

## Ek sıkılaştırma

Bozuk bir sentetik satır bütün tabloyu durdurmaz. Doğum kimliği aynı olup özet uymayan satır atlanır, bayrağı durur, çıkış 3 ve `atlandi` 42501 yazılır.

Aynı anahtarla yeniden oluşan satırın doğum kimliği bayraktakinden farklıysa bayrak ve damga kalkar, iş satırı durur, çıkış 3 ve `atlandi` `bayat` yazılır. Bu, temizlik dışında silinip aynı anahtarla yeniden yazılan satırın eski bayrak yüzünden silinmemesi içindir.

`ctid` satırın yeridir. `VACUUM FULL` bu yeri değiştirir. O sentetikler, yükleyici `yukle` ile aynı doğum kimliğinde bayrağı tazelemeden silinmez.

Canlı DEV veritabanının adı `mdorm_dev` olabilir. Klasör adı `MDORM-DEV` veritabanı adı değildir. `kuru`, `yukle`, `temizle` ve `onayla` bu ada karşı çalışır. `postgres` ve `PROD` reddedilir. Düz HTTP açılmaz. Sahneleme duman betiği `mdorm_dev` adını reddetmeye devam eder. Bu, sahne kökünün canlı DEV veritabanına yazmaması içindir.

`alembic downgrade 0056_sentetik_bayrak` uygulamanın `sentetik_kayit` INSERT yetkisini geri verir. Bu revizyonda `temizle --onayla` çalıştırılmaz.

`0059` inişi `mdorm_istek_ac` denetimini 0039 gövdesine (`session_user` yalnız `mdorm_app`) döndürür ve `mdorm_loader` üzerindeki `mdorm_satir_dogum_yaz` EXECUTE kalıntısını geri alır.

## Geri alma ve prova

`alembic downgrade 0059_sentetik_yukleyici` doğum sütununu ve anahtar kilidini kaldırır, 0059 işlevlerini geri yükler. Bir adım daha, `0058`, yükleyici kilidini ve çocuk bayrağını kaldırır. `0056` INSERT yetkisini açar. O revizyonda temizlik çalıştırılmaz.

Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi boş bir `0040` kurulumuyla aynı değildir. `0051_down` olay işlevlerinin 0051 gövdesini bırakır.

Yerinde prova, son 24 saatte alınmış yedeği ister. Süre yedek dosyasının zamanıdır. Yeni bir süre uydurulmadı.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz.

`training_catalog` üzerinde iki adımlı kimlik takası `test_b132_1_kimlik_takasi` ile kapanır. Uygulama rolü anahtarı yazamaz. Anahtarı yazabilen rol takası yaptığında `2001-01-01` damgalı gerçek satır `temizle --onayla` sonrasında durur. Bu, üretimin kabulü değildir.

Yükseltilmemiş PowerShell 5.1. Tek satır. Sır dosyasındaki veritabanı adı `mdorm_dev` iken de çalışır:

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Sentetik-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle
```

`Islem` değerleri: `kuru`, `yukle`, `temizle`, `onayla`. Sır basılmaz. `PROD` ve `postgres` veritabanı adı komutu kapatır. `mdorm_dev` kapatmaz. Sarmalayıcı bağlantı adresini çocuk sürecin ortamına yazmaz.

Sahneleme dumanı `mdorm_dev`, `postgres` ve `PROD` değerini reddeder. Uygulama ve sahip adreslerinin veritabanı adı `-Database` ile aynı olmalıdır. Düz HTTP açmaz.

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\scripts\windows\e2e-smoke.ps1 -StagingRoot C:\MDORM-STAGE -Database mdorm_stage
```

Girişten sonra okuma yolu `/anaveri`.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 552 geçti, 0 kaldı, 0 hata, 1 atlandı, 553 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

`tests/e2e` içinde 17 test vardır. Alan listesi `test_on_uc_alan_uctan_uca` sonucudur ve testin geçici dizinine yazılır.

| Alan | Yüklenen |
| --- | --- |
| Finans | 5 |
| Maliyet | 5 |
| Kalite ve Standartlar | 5 |
| Marka Bazlı ve Operasyon Veri Sağlayıcı | 72 |
| Koyuncunun Veri Kaynağı olduğu Lokasyonlar | 10 |
| Business Partner İş Ortağı | 16 |
| Lojistik Partner | 30 |
| Gümrükleme | 10 |
| Ortak Hizmet | 20 |
| İnsan Kaynakları | 5 |
| Yönetim | 5 |
| Üretim | 5 |
| Hukuk ve Legal Operasyonlar (Sözleşme Yönetimi) | 5 |

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP ve 59b, GS1 öneki, kategori ağacı, UN listesi, 12b JVO, tam DMN, güven parametresi, SLA, e-fatura listesi, saklama süresi, 42c türleri, A/B/T hüküm derlemesi, WP-06 metni, RabbitMQ, CRM, WP-08 bağlayıcıları, İK senkronu, canlı SIEM, 12 ay şema desteği, PROD kapasite kabulü ve PROD promosyonu dış karardır. MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. OIDC yetkilendirme kodu akışı yoktur.
