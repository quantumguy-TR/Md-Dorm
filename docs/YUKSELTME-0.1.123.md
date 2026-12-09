# MDORM 0.1.123.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. 0001–0048 göç baytları değişmedi. Yeni göç `0049_kart_taraf`. Head budur.

0.1.122 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Y-122 ve O-121

| Madde | Sonuç |
| --- | --- |
| Y-122-1 | Kartın Koyuncu tarafı `karsi_taraf_id`, aktifleşecek taraf `aktivasyon_party_id` alanındadır. Aktivasyon, bu alan aktifleşen tarafa eşitse ya da boşken atomik bağlanırsa geçer. Başka tarafın kartı ve eşzamanlı ikinci onay reddedilir. `/v1/contracts` aday ve doğrulanmamış aday taraf için kart açar. Kart açmak finans kapısını açmaz. CLM `YENI` ve `BAGLA` bu kartla tarafı aktife alır, fatura uygun olur. |
| O-121-1 | UI `/kullanicilar/rol` ve API aynı `rol_ver` kontrolünden geçer. Ayrıcalıklı rol teslim alansız verilmez. Parola formda görünmez. |
| O-121-2 | `mdorm_olay_durum` aktör ister. `aktiflesti` yalnız `BEKLIYOR` iken `GONDERILDI` olur. Yeniden kuyruk ve `OLU` reddedilir. Geçiş `olay_durum_iz` satırına yazılır. |
| O-121-4 | Süper kullanıcı göçü uzantı üyesi olmayan işlevlerin ve tabloların sahibini `mdorm_owner` yapar. Yapamazsa göç durur. `02_grant_app.sql` hem süper kullanıcı hem `mdorm_owner` yolunda çıkış 0 döner. |
| O-122-5 | 0049, fonksiyon oluşturan rolün varsayılan `PUBLIC` icra hakkını kapatır ve inişte bunu geri açmaz. 0048 inişinden gelen `mdorm_giris_sayac` `PUBLIC` icra almaz. |
| O-122-6 | Göç özeti `tests/fixtures/goc-sha-0.1.123.sha256` dosyasındadır. 0001–0049 dahildir. |

## Windows

Yeni PowerShell betiği yoktur. `chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Yerinde yükseltme `02_grant_app.sql` dosyasını yeniden uygular. Elle `GRANT` veya `REVOKE` yoktur.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 503 geçti, 0 kaldı, 0 hata, 1 atlandı, 504 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. 0040'a inince `altin_yasam` DELETE biti ve `party.approved_by` sütun UPDATE'i sevk edilmiş 0045 inişinden kalır. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır. O-116-1…4 kapanmadı. `GeriYukle-Kopya.ps1` kopya aracıdır.
