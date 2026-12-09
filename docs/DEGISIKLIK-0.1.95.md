# MDORM 0.1.95.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.94 durur. Head `0028_kural_karar` durur. Yeni göç dosyası yoktur; `0028` metni mükerrer açık öneride anlaşılır hatayla durur.

- `Yukselt-Canli` yalnız gerçek başarıda çıkış 0 döner. Geri alınıp eski sürüm ayaktaysa çıkış 2, geri alma da başarısızsa çıkış 3 döner.
- Canlı yükseltme notu taze yedek, `Prova-Yerinde.ps1` ve yükseltme sırasını tam yolla yazar. 17 Kasım yedeğine atıf yoktur.
- Boş JSON nesnesinde 500 dönen sekiz uç artık `422` ve `BICIM` döner: `POST /v1/anaveri/kritik-tarihler`, `POST /v1/anaveri/teminat-baglari`, `POST /v1/customer-packs`, `POST /v1/legal-holds`, `POST /v1/merges`, `POST /v1/org-units`, `POST /v1/org-units/succession`, `POST /v1/products/{product_id}/categories`.
- `0028` göçü mükerrer açık kural önerisi varsa `mukerrer karar kimligi` diyerek durur. Şema `0027_nexus_dikey` kalır.
