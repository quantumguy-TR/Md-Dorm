# MDORM 0.1.131.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0058_sentetik_dogum`. Head budur. 0.1.100, 0.1.120, 0.1.125, 0.1.126, 0.1.127, 0.1.128, 0.1.129 ve 0.1.130 üzerinden `alembic upgrade head` bu göçe çıkar. 0001–0057 baytları değişmedi. Özet `tests/fixtures/goc-sha-0.1.131.sha256`.

0.1.126, 0.1.127, 0.1.128, 0.1.129 ve 0.1.130 kilitleri durur. Sentetik yük bu pakettedir.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-130-1 | `mdorm_sentetik_isaret` bilet, yazar ve `SENTETİK` işaretine ek olarak satırın bu işlemde doğmuş olmasını ister. Doğum damgasını yalnız ekleme tetiği yazar; uygulama o tabloya yazamaz. Onaylı ve daha önce işlenmiş satır, unvanı ve `requested_by` değeri değiştirilse bile işaretlenemez. Temizlik, saklanan özeti ve doğum damgasını satırın güncel haliyle yeniden kontrol eder. Üç onaylı gerçek parti ve onların `party_identifier`, `altin_yasam`, `altin_yasam_iz` satırları `temizle --onayla` sonrasında durur. |

## Ek sıkılaştırma

| Madde | Sonuç |
| --- | --- |
| N-130-1 | `temizle --onayla` işaretli satırların `entity_version` geçmişini de siler. Silme yalnız `mdorm.sentetik_temizle=on` iken ve bayrak dururken, uygulama rolü dışında çalışır. Aynı veritabanında yük, temizle, yeniden yük tamamlanır. |
| N-130-2 | `SOZLESME_TURU/SENTETIK` başka etiketle duruyorsa yük geri alınır. İleti: `SOZLESME_TURU/SENTETIK katalog değeri başka etiketle duruyor. Üstüne yazılmadı.` Etiket değiştirilmez. |
| N-130-3 | Komut, kurulum sır dosyasındaki bağlantı adreslerini `os.environ` içine yazmaz. `--kurulum` kökünde `secrets/mdorm-dev.env` veya `sir/karar.bilet` yoksa komut çalışma dizinine düşmez ve bunu açıkça yazar. |
| N-130-4 | Duman betiği uygulama adresine ek olarak sahip adresinin veritabanı adını da parametreyle karşılaştırır. `http` şeması adresin kendisinden okunur. Betik bu reddi çalıştırır. |
| N-130-5 | `alembic downgrade 0056_sentetik_bayrak` uygulamanın `sentetik_kayit` INSERT yetkisini geri verir. Bu revizyonda `temizle --onayla` çalıştırılmaz. |

## Geri alma ve prova

`alembic downgrade 0057_sentetik_bilet` doğum damgasını kaldırır ve bayrak yazımını 0.1.130 haline getirir. INSERT yetkisi bu adımda açılmaz. Bir adım daha, `alembic downgrade 0056_sentetik_bayrak`, o yetkiyi geri verir. 0056 revizyonunda temizlik çalıştırılmaz.

Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi boş bir `0040` kurulumuyla aynı değildir. `0051_down` olay işlevlerinin 0051 gövdesini bırakır.

Yerinde prova, son 24 saatte alınmış yedeği ister. Süre yedek dosyasının zamanıdır. Yeni bir süre uydurulmadı.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz.

Yükseltilmemiş PowerShell 5.1. Tek satır, kurulum kökünden:

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Sentetik-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle
```

`Islem` değerleri: `kuru`, `yukle`, `temizle`, `onayla`. Sır basılmaz. `PROD` ve eksik bilet dosyası komutu kapatır. Sarmalayıcı bağlantı adresini çocuk sürecin ortamına yazmaz. Komut adresi kurulum dosyasından okur.

Sahneleme dumanı, `mdorm_dev` adını ve `PROD` değerini reddeder. Uygulama ve sahip adreslerinin veritabanı adı `-Database` ile aynı olmalıdır. Düz HTTP açmaz. Sahne kökünde `secrets\mdorm-dev.env`, `sir\karar.bilet` ve `.venv\Scripts\python.exe` durur.

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\scripts\windows\e2e-smoke.ps1 -StagingRoot C:\MDORM-STAGE -Database mdorm_stage
```

Girişten sonra okuma yolu `/anaveri`.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 549 geçti, 0 kaldı, 0 hata, 1 atlandı, 550 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

`tests/e2e` içinde 14 test vardır. Alan tablosu `test_on_uc_alan_uctan_uca` sonucudur.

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
