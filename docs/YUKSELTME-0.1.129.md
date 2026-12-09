# MDORM 0.1.129.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. 86 gereksinimin kabulü iddia edilmez. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. Yeni göç `0056_sentetik_bayrak`. Head budur. 0.1.100, 0.1.120, 0.1.125, 0.1.126, 0.1.127 ve 0.1.128 üzerinden `alembic upgrade head` bu göçe çıkar. 0001–0050 baytları değişmedi. Özet `tests/fixtures/goc-sha-0.1.129.sha256`.

0.1.126 ve 0.1.127 kilitleri durur. Kapı 2 onaysız kartı yürürlüğe almaz. `mdorm_acl_kopya` sahibi `mdorm_owner` kalır. `1e140000` ve `1e-140000` kredi değerleri `422` döner.

## Kapananlar

| Madde | Sonuç |
| --- | --- |
| B-128-1 | `python -m mdorm sentetik yukle` çalışır. Karar bileti, sunucunun okuduğu `MDORM_KARAR_BILET_DOSYA` dosyasından gelir. Sır ortam değişkenine konmaz. |
| B-128-2 | `/anaveri` kişi kartı, `GET /v1/parties/{id}` ile aynı maskeyi kullanır. Uzman ve kontrol rolleri TCKN ile adı açık görmez. Okuma `access_audit` kaydı yazar. |
| Kredi ölçeği | Ondalık basamağı 16383'ü aşan değer, örneğin `1e-20000`, `422` döner. |
| Eski kapı | `TASLAK` veya `KAPI1_BEKLIYOR` durumda kalmış `GECTI` kapı, yükseltmede `BEKLIYOR` olur. Kapı 2 yalnız durumu `KAPI2_BEKLIYOR` olan kartı yürürlüğe alır. |
| Sentetik bayrak | Silme ölçütü `sentetik_kayit` satırıdır. Adı `SENTETİK` ile başlayan işaretsiz kayıt silinmez. |
| Kart kilidi | Uygulama rolü `valid_from` ve `version` sütunlarını da güncelleyemez. |

## İniş sınırı

`0056_down` bayrak tablosunu düşer ve kapı işlevini 0054 haline getirir. Sıfırlanan eski kapı değeri geri yazılmaz. Head'den `0040` inişi, boş bir `0040` kurulumuyla aynı şemayı vermez. Bu sürüm bunu değiştirmez. `0051_down` `mdorm_olay_durum` ve `mdorm_olay_koy` gövdelerini 0051 halinde bırakır. 0.1.125'te uygulanmış göçün eski NULL `proacl` değeri geri gelmez.

## Sentetik veri

Bu yük gerçek içe aktarma değildir. Matris bunu kanıt saymaz. `MDM-N-007` yapılmadı olarak durur.

Komut, sunucuyu açan betiğin verdiği bilet dosyasını kullanır. Dosya `{kurulum}\sir\karar.bilet` yoludur. Sır değeri komuta veya ortama yazılmaz.

Yükseltilmemiş PowerShell 5.1, `C:\MDORM-DEV`:

```powershell
cd C:\MDORM-DEV
.\.venv\Scripts\python.exe -m mdorm sentetik yukle --kuru
.\.venv\Scripts\python.exe -m mdorm sentetik yukle
.\.venv\Scripts\python.exe -m mdorm sentetik temizle
.\.venv\Scripts\python.exe -m mdorm sentetik temizle --onayla
```

`--kuru` sayıları yazar, tabloya dokunmaz. `yukle` ikinci kez çoğaltmaz; 0.1.128'den kalan tohum satırını bayrağa alır. `temizle` sayar. `--onayla` yalnız bayraklı satırı siler ve sahip bağlantısı ister. `PROD` çıkış 3 verir. Kutu olayı yayınlanmaz.

Girişten sonra okuma yolu `/anaveri`. Oturum yoksa `/giris` yoluna döner.

## İz

Matris sayıları değişmedi. Kabul iddiası yoktur.

## Beklenti

Test beklentisi gevşetilmedi. Kilidi kanıtlayan testler uygulama rolü ve API üzerinden yürür. Komut testi `python -m mdorm sentetik` girişini, bilet dosyasıyla ve sır ortam değişkeni olmadan çağırır.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_ALLOW_SYNTHETIC_OIDC`, `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_EXTERNAL_LIVE_CALLS`, `MDORM_LOGO_WRITE_ENABLED`.

## Bu konaktaki test

PostgreSQL 16. Açılan zip. `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 530 geçti, 0 kaldı, 0 hata, 1 atlandı, 531 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Kapalı kalanlar

Alan kartı, canlı Logo/ERP ve 59b, GS1 öneki, kategori ağacı, UN listesi, 12b JVO, tam DMN, güven parametresi, SLA, e-fatura listesi, saklama süresi, 42c türleri, A/B/T hüküm derlemesi, WP-06 metni, RabbitMQ, CRM, WP-08 bağlayıcıları, İK senkronu, canlı SIEM, 12 ay şema desteği, PROD kapasite kabulü ve PROD promosyonu dış karardır. MERNİS, MERSİS, KPS ve Apivom sözleşmesi yoktur. OIDC yetkilendirme kodu akışı yoktur.
