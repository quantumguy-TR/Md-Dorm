# MDORM 0.1.132.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Bağımsız inceleme PASS demeden kabul edilmiş sayılmaz. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0059_sentetik_yukleyici`. Head budur. 0001–0057 baytları 0.1.130 ile aynıdır. `0058_down` yalnız `mdorm_sentetik_satir` üzerindeki uygulama EXECUTE kalıntısını geri alır.

Yükseltmeden önce süper kullanıcı ile bir kez:

```sql
\i deploy/sql/03_yukleyici_rol.sql
```

Bu rol `NOLOGIN`'dir. API süreci `SET ROLE` yapamaz. Parola taşımaz.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-131-1 | `party_identifier`, `party_role`, `party_company_link`, `altin_yasam` ve `altin_yasam_iz` yalnız kendi `sentetik_kayit` girdisi varsa silinir. Yükleyici bu çocukları da işaretler. Özet `party_id` değerini de tutar. Uygulama rolü `party_id` sütununu güncelleyemez (`ebeveyn yazilamaz`). |
| B-131-2 | Doğum damgası `AFTER INSERT` tetiğindedir. Çakışan `INSERT … ON CONFLICT DO NOTHING` damgayı oynatmaz. İşaret, her tabloda damganın ve `xmin` değerinin bu işlem olduğunu ister. `mdorm_sentetik_isaret` yalnız `mdorm_loader` rolüne açıktır. |

## Ek sıkılaştırma

Bozuk bir sentetik satır bütün tabloyu durdurmaz. Koruma o satırı atlar, bayrağını bırakır ve çıkış 3 ile `atlandi` yazar. Silinen sentetiklerin damgası da kalkar.

Klasör adı `MDORM-DEV` olabilir. Sır dosyasındaki veritabanı adı `mdorm_dev` veya `postgres` ise komut ve sarmalayıcı reddeder. Duman betiği de `mdorm_dev` adını reddeder. Kurulum veritabanına bu iki addan başka bir ad verilmelidir.

`alembic downgrade 0056_sentetik_bayrak` uygulamanın `sentetik_kayit` INSERT yetkisini geri verir. Bu revizyonda `temizle --onayla` çalıştırılmaz.

## Geri alma ve prova

`alembic downgrade 0058_sentetik_dogum` yükleyici kilidini ve çocuk bayrağını kaldırır. `0058_down` artık `mdorm_sentetik_satir` EXECUTE kalıntısını da geri alır. Bir adım daha, `0056`, INSERT yetkisini açar. O revizyonda temizlik çalıştırılmaz.

Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi boş bir `0040` kurulumuyla aynı değildir. `0051_down` olay işlevlerinin 0051 gövdesini bırakır.

Yerinde prova, son 24 saatte alınmış yedeği ister. Süre yedek dosyasının zamanıdır. Yeni bir süre uydurulmadı.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz.

Doğrudan unvan değiştirip işaretleme, çocuk satırı başka partiye bağlama ve çakışan eklemeyle damga sahteleme yollarında onaylı gerçek satırlar `temizle --onayla` sonrasında durur. Bu, üretimin kabulü değildir.

Yükseltilmemiş PowerShell 5.1. Tek satır:

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Sentetik-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle
```

`Islem` değerleri: `kuru`, `yukle`, `temizle`, `onayla`. Sır basılmaz. `PROD`, `postgres` ve `mdorm_dev` veritabanı adı komutu kapatır. Sarmalayıcı bağlantı adresini çocuk sürecin ortamına yazmaz.

Sahneleme dumanı `mdorm_dev` ve `PROD` değerini reddeder. Uygulama ve sahip adreslerinin veritabanı adı `-Database` ile aynı olmalıdır. Düz HTTP açmaz.

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\scripts\windows\e2e-smoke.ps1 -StagingRoot C:\MDORM-STAGE -Database mdorm_stage
```

Girişten sonra okuma yolu `/anaveri`.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 551 geçti, 0 kaldı, 0 hata, 1 atlandı, 552 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

`tests/e2e` içinde 16 test vardır. Alan listesi `test_on_uc_alan_uctan_uca` sonucudur ve testin geçici dizinine yazılır.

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
