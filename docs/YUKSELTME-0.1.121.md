# MDORM 0.1.121.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı yoktur. Nexus'a yazma yoktur. 0001–0046 göç baytları değişmedi. Yeni göç `0047_kimlik_zarf`. Head budur.

0.1.120 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## O-120

| Madde | Sonuç |
| --- | --- |
| O-120-1 | BT'nin pasifleştirdiği OIDC kullanıcısı sonraki istekte açılmaz. Pasif yerel hesap her girişte reddedilir. |
| O-120-2 | `veri_yonetimi`, `kvkk` ve `onaylayici` ilk parolası açan BT'ye verilmez. Zarf ayrı bir Veri Yönetimi veya KVKK kullanıcısına gider. Açan kişi zarfı okuyamaz. |
| O-120-3 | OIDC kimliği `oidc:` ile başlar. Yerel kimlik ULID kalır. Aynı konu dizesi yerel satırı değiştirmez. |
| O-120-4 | `mdorm_app` artık `app_user` güncelleyemez, `YAYINDA` istisna ekleyemez, `altin_yasam_iz` ve `olay_kutu` ekleyemez. Sahte `aktiflesti` olayı reddedilir. |
| O-120-5 | Aktivasyon kartı tarafın kendisine bağlıdır. Başka tarafın kartı reddedilir. |
| O-120-6 | Bilet uyuşmazlığı `403` ve `BILET` döner. İstek tamamlanmaz. |
| O-120-7 | İz kaynağı `oturum`, `oidc`, `sistem`, `goc`, `clm` veya `esleme` olur. İlk satır `sistem`, CLM `clm`, sentetik belirteç `oidc` yazar. |
| O-120-8 | Süper kullanıcı göçü işlev sahibini `mdorm_owner` yapar. Yapamazsa `kurulum durdu` ile durur. Yeni PowerShell betiği yoktur. |
| O-120-9 | `0047_down` 0046 hâline döner. 0041–0046 iniş betikleri sevk edildiği gibi durur. `0001`–`0046` SHA özeti `tests/fixtures/goc-sha-0.1.121.sha256` içindedir. 0040'a inince tek katalog farkı `altin_yasam` üzerinde `mdorm_app` DELETE bitidir. Bunu sevk edilmiş `0045_down.sql` yazar. Bu paket o dosyayı değiştirmez. |
| O-120-10 | O-116-1, O-116-2 ve O-116-3 durur ve kapanır. O-116-4 canlı `karar.bilet` yolu kapanır. `GeriYukle-Kopya.ps1` ayrı bir kopya aracı olarak durur. Canlı `sir` dizinini yazmaz. |

## Windows

`chmod` yoktur. 0.1.115 ve 0.1.116 `icacls` kuralları durur. Yerinde yükseltme `02_grant_app.sql` dosyasını yeniden uygular. Elle `GRANT` veya `REVOKE` yoktur. İkinci uygulama aynı yetkide kalır.

## Bayraklar

Hepsi varsayılan kapalıdır: `MDORM_OLAY_WEBHOOK_ACIK`, `MDORM_OLAY_IMZA_DOSYA`, `MDORM_OLAY_UC_IZIN` boş, `MDORM_DOGRULAMA_SAGLAYICI=kapali`, `MDORM_IZLEME_ACIK`, `MDORM_IZLEME_TCKN`.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 491 geçti, 0 kaldı, 0 hata, 1 atlandı, 492 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.

## Açık kalanlar

Canlı sağlayıcı ve RabbitMQ adaptörü yoktur. İzleme kayıtlı bir zamanlanmış görev değildir. 0040'a inilince `altin_yasam` DELETE biti sevk edilmiş 0045 inişinden kalır. Ayırma `party.status` değerini `AKTIF` yazabilir. Yaşam pasif kalır. `GeriYukle-Kopya.ps1` kopya veritabanı içindir. Canlı `sir` yazmaz.
