# MDORM 0.1.130.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0057_sentetik_bilet`. Head budur. 0.1.100, 0.1.120, 0.1.125, 0.1.126, 0.1.127, 0.1.128 ve 0.1.129 üzerinden `alembic upgrade head` bu göçe çıkar. 0001–0056 baytları değişmedi. Özet `tests/fixtures/goc-sha-0.1.130.sha256`.

0.1.126, 0.1.127, 0.1.128 ve 0.1.129 kilitleri durur. Sentetik yük bu pakettedir.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-129-1 | `mdorm_app` `sentetik_kayit` tablosuna ekleyemez. Bayrağı yalnız `mdorm_sentetik_isaret` yazar. İşlev bilet ister ve satırın yazarı ile `SENTETİK` / `SENTETIK-` işaretini kontrol eder. Ebeveyn silme koruması `tablo` sütununu da eşler. `('uydurma', kimlik)` satırı çocukları sentetik saymaz. |
| B-129-2 | Komut, `MDORM_*` ortamı boşken kurulum kökündeki `secrets\mdorm-dev.env` ve `sir\karar.bilet` dosyasını okur. Sır değeri ortama yazılmaz. Windows sarmalayıcısı `deploy\windows\Sentetik-MDORM.ps1` aynı dosyaları okur ve çağıran ortamı geri alır. |

## Ek sıkılaştırma

Ayrılmış `SENTETIK-*` kimliği taşıyan ve adı `SENTETİK` ile başlamayan kayıt benimsenmez. `temizle --onayla` bir satırın işaretsiz çocuğu yüzünden tüm işi geri almaz; o tabloyu atlar, `atlandi` satırı yazar ve çıkış 3 döner. Bayrak, silinemeyen satırda durur.

Uçtan uca koşu, rapor düğümünün bayrağının kök satır silinmeden düştüğünü gösterdi. Bayrak artık tablonun bütün silme adımlarından sonra kalkar. Bu yüzden organizasyon birimi de temizlenir.

## Geri alma ve prova

`alembic downgrade 0056_sentetik_bayrak` bayrak yazımını 0.1.129 haline getirir ve uygulamanın `INSERT` yetkisini geri verir. Bu revizyonda `temizle --onayla` çalıştırılmaz. Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi boş bir `0040` kurulumuyla aynı değildir. `0051_down` olay işlevlerinin 0051 gövdesini bırakır.

Yerinde prova, son 24 saatte alınmış yedeği ister. Süre yedek dosyasının zamanıdır. Yeni bir süre uydurulmadı.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz.

Yükseltilmemiş PowerShell 5.1. Tek satır, kurulum kökünden:

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\deploy\windows\Sentetik-MDORM.ps1 -InstallRoot C:\MDORM-DEV -Islem yukle
```

`Islem` değerleri: `kuru`, `yukle`, `temizle`, `onayla`. Sır basılmaz. `PROD` ve eksik bilet dosyası komutu kapatır.

Sahneleme dumanı, `mdorm_dev` adını ve `PROD` değerini reddeder. Düz HTTP açmaz. Sahne kökünde `secrets\mdorm-dev.env`, `sir\karar.bilet` ve `.venv\Scripts\python.exe` durur. Dosyadaki veritabanı adı parametreyle aynı olmak zorundadır.

```powershell
powershell.exe -NoProfile -File C:\MDORM-DEV\scripts\windows\e2e-smoke.ps1 -StagingRoot C:\MDORM-STAGE -Database mdorm_stage
```

Girişten sonra okuma yolu `/anaveri`.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 543 geçti, 0 kaldı, 0 hata, 1 atlandı, 544 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

`tests/e2e` içinde 10 test vardır. Alan tablosu bu koşunun `test_on_uc_alan_uctan_uca` sonucudur.

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP ve 59b, GS1 öneki, kategori ağacı, UN listesi, 12b JVO, tam DMN, güven parametresi, SLA, e-fatura listesi, saklama süresi, 42c türleri, A/B/T hüküm derlemesi, WP-06 metni, RabbitMQ, CRM, WP-08 bağlayıcıları, İK senkronu, canlı SIEM, 12 ay şema desteği, PROD kapasite kabulü ve PROD promosyonu dış karardır. MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. OIDC yetkilendirme kodu akışı yoktur.
