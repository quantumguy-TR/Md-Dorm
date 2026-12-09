# MDORM 0.1.130.dev0 değişiklik notu

DEV içindir. Kabul iddiası yoktur. Yeni göç `0057_sentetik_bilet`.

B-129-1: Uygulama rolü `sentetik_kayit` tablosuna yazamaz. Bayrak `mdorm_sentetik_isaret` ile, açık bilet ve satırın kendi işareti varken yazılır. Silme koruması ebeveyni tablo adıyla eşler.

B-129-2: `MDORM_*` boşken komut `secrets\mdorm-dev.env` ve `sir\karar.bilet` dosyasını okur. Windows tek satırı `deploy\windows\Sentetik-MDORM.ps1` dosyasıdır. Sahneleme dumanı `scripts\windows\e2e-smoke.ps1` dosyasındadır.

Uçtan uca test, rapor düğümü bayrağının erken silindiğini gösterdi. Bayrak artık tablonun silme adımları bitince kalkar.
