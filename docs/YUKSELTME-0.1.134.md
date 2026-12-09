# MDORM 0.1.134.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Bağımsız inceleme PASS demeden kabul edilmiş sayılmaz. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0061_sentetik_ebeveyn`. Head budur. 0001–0057 baytları 0.1.130 ile aynıdır.

Yükseltmeden önce süper kullanıcı ile bir kez:

```sql
\i deploy/sql/03_yukleyici_rol.sql
```

Bu rol `NOLOGIN`'dir. Parola taşımaz. API süreci `SET ROLE` yapamaz. Rol yoksa `0059` yükseltmesi `mdorm_loader yok` ile geri alınır.

0.1.132'den bu pakete, `temizle --onayla` yükseltmeden önce çalıştırılmalıdır. O bayraklarda satır doğum kimliği yoktur (`dogum_satir` boştur). 0.1.133 ve sonrası bu bayrağı silme izni saymaz. Satır duruyorsa temizlik onu atlar, bayrağını bırakır ve çıkış 3 verir. 0.1.100 gibi daha eski bir kurulumda bu bayrak yoktur; o yol ayrıca 0.1.132 temizliği istemez.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-133-1 | `mdorm_sentetik_kimlik` sütunları kilit listesindedir. `list_code` ve `value_code` dahildir. Uygulama `SOZLESME_TURU` değer kodunu yazamaz (`kimlik yazilamaz`). `configurable_value`, `contract_type`, `grup_sirket`, `altin_yasam_iz` ve `representation_member` silme koruması taşır. |
| B-133-2 | Satırın kendi `sentetik_kayit` girdisi varsa ve bu girdi tutmuyorsa ebeveyn bayrağı devralınmaz. Silme koruması silinen satırın kendi `mdorm_dogum`, `xmin` ve `ctid` değerine bakar. `bom_line` üzerinde sahip ve yükleyici takası gerçek satırı silmez. |
| B-133-3 | `0060` inişi, kolonlar düşmeden `mdorm_sentetik_bayrak_tutar` gövdesini 0058 haline getirir. Head'den `0059` inişinin şeması ve yetkisi, doğrudan `0059` kurulumunun `pg_dump --schema-only` çıktısıyla aynıdır. O revizyonda `yukle` ve `temizle --onayla` çalışır. |

`altin_yasam` bayrağı tutmayan satırı atlar. Bayrağı olmayan yaşam satırı silinebilir; bu, yaşam kapısı testinin eksik satır kurması içindir.

## Ek sıkılaştırma

Bozuk bir sentetik satır bütün tabloyu durdurmaz. Doğum kimliği aynı olup özet uymayan satır atlanır, bayrağı durur, çıkış 3 ve `atlandi` 42501 yazılır.

Aynı anahtarla yeniden oluşan satırın doğum kimliği bayraktakinden farklıysa bayrak ve damga kalkar, iş satırı durur, çıkış 3 ve `atlandi` `bayat` yazılır.

`ctid` satırın yeridir. `VACUUM FULL` bu yeri değiştirir. O sentetikler, yükleyici `yukle` ile aynı doğum kimliğinde bayrağı tazelemeden silinmez.

Canlı DEV veritabanının adı `mdorm_dev` olabilir. Klasör adı `MDORM-DEV` veritabanı adı değildir. `kuru`, `yukle`, `temizle` ve `onayla` bu ada karşı çalışır. Veritabanı adı `postgres` veya `PROD` ise komut reddeder. `MDORM_ENV=PROD` ayrıca reddedilir. Düz HTTP açılmaz. Sahneleme duman betiği `mdorm_dev` adını reddetmeye devam eder.

`alembic downgrade 0056_sentetik_bayrak` uygulamanın `sentetik_kayit` INSERT yetkisini geri verir. Bu revizyonda `temizle --onayla` çalıştırılmaz.

`0059` inişi `mdorm_istek_ac` denetimini 0039 gövdesine döndürür ve `mdorm_loader` üzerindeki `mdorm_satir_dogum_yaz` EXECUTE kalıntısını geri alır.

## Geri alma ve prova

`alembic downgrade 0059_sentetik_yukleyici` doğum sütununu, anahtar kilidini ve 0061 tetiklerini kaldırır. Bayrak işlevi 0058 gövdesine döner, sonra yeni kolonlar düşer. Bir adım daha, `0058`, yükleyici kilidini kaldırır. `0056` INSERT yetkisini açar. O revizyonda temizlik çalıştırılmaz.

Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi boş bir `0040` kurulumuyla aynı değildir. `0051_down` olay işlevlerinin 0051 gövdesini bırakır.

Yerinde prova, son 24 saatte alınmış yedeği ister. Süre yedek dosyasının zamanıdır. Yeni bir süre uydurulmadı.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz.

Kalıcı sınamalar: `test_b133_1_katalog_degeri_takas_edilemez`, `test_b133_2_ebeveyn_bayrak_cocugu_silmez`, `test_b133_3_inis_0059_sema_ve_temizlik`. Bu, üretimin kabulü değildir.

Yükseltilmemiş PowerShell 5.1. Tek satır. Sır dosyasındaki veritabanı adı `mdorm_dev` iken de çalışır:

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Sentetik-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle
```

`Islem` değerleri: `kuru`, `yukle`, `temizle`, `onayla`. Sır basılmaz. `MDORM_ENV=PROD` komutu kapatır. Veritabanı adı `postgres` veya `PROD` ise komut kapanır. `mdorm_dev` kapatmaz. Sarmalayıcı bağlantı adresini çocuk sürecin ortamına yazmaz.

Sahneleme dumanı `mdorm_dev`, `postgres` ve `PROD` ortamını reddeder. Uygulama ve sahip adreslerinin veritabanı adı `-Database` ile aynı olmalıdır. Düz HTTP açmaz.

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\scripts\windows\e2e-smoke.ps1 -StagingRoot C:\MDORM-STAGE -Database mdorm_stage
```

Girişten sonra okuma yolu `/anaveri`.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 555 geçti, 0 kaldı, 0 hata, 1 atlandı, 556 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

`tests/e2e` içinde 20 test vardır. Alan listesi `test_on_uc_alan_uctan_uca` sonucudur ve testin geçici dizinine yazılır.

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
