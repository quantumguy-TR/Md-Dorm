# MDORM 0.1.37.dev0 değişiklik notu

0.1.36 paketinin (`bb7f6b37e3b98115b1ce6d6266a401f39798b1e7093aa5491be8fbd0daa796bd`) incelemesinde kalan beş maddeyi kapatır. İnceleme GEÇTİ. Bu sürüm DEV/test içindir. Üretim, UAT ve 86 madde kabulü değildir.

## Düzeltmeler

1. CLM servis sır dosyası Windows'ta ACL ile doğrulanır. Okuma hakkı yalnız dosya sahibi, `SYSTEM` ve `Administrators` olabilir. `Everyone`, `Users` ve `Authenticated Users` okuması süreci açmaz. Başka bir hesaba okuma da açmaz. Linux'ta karar, taklit edilen ACL okuyucusuyla sınanır. Uymayan dosyanın içeriği yüklenmez.

2. `CLM_OKUYUCU` için izin listesi yalnız `/api/v1/taraf` altıdır. OIDC ve statik belirteç `/v1/parameters`, `/v1/identity/provider` ve diğer uçlarda `403` / `YETKI` alır.

3. Ödeme penceresi iş verisi okuru olmadan açılmaz.

4. Belirteçsiz veya geçersiz `/api/v1/taraf` çağrıları denetlenir. Satırda belirteç yoktur. Aynı kaynaktan anonim denetim dakikada sınırlıdır.

5. Yetkili kaydına sunucu saatine göre `gecerli` ve `gecersizlik_nedeni` eklendi. Neden `IPTAL`, `SURESI_DOLDU` veya `HENUZ_BASLAMADI` olur. İptal önce gelir. Sözleşme `docs/CLM-TARAF-API.md` içindedir.

Göç ve yazma ucu eklenmedi.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 176 geçti, 0 kaldı, 4 atlandı. Toplam 180.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: laboratuvar sır dosyası bu koşuda yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok.

Windows ACL'nin kendisi bu Linux koşusunda `icacls` ile ölçülmedi. Karar fonksiyonu taklit ACL ile geçti.
