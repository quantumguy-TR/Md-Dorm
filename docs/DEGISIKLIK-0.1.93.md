# MDORM 0.1.93.dev0 değişiklik notu

DEV dilimidir. Canlı Nexus çağrısı yoktur. 0.1.92 durur. Head `0027_nexus_dikey` olur. Göç yalnız `ref_sector` dikeyini düzeltir.

- MDORM'dan Nexus'a salt okuma `X-Nexus-Key` başlığı kullanır. Sır URL'de ve günlükte yoktur. OAuth2 ve mTLS yoktur. Uçlar `GET /health`, `/api/decisions`, `/api/decisions/{id}`, `/api/rules/katalog`, `/api/rules/actions`, `/api/rules/dynamic`. Zaman aşımı 3 saniyedir. 8800 ve canlı çağrı kapalıdır. Nexus sürümü `1.15.1` dir.
- Karar kimliği `^[0-9a-f]{12}$` dir. `kkdm_package_id` serbest metindir. ULID beklenmez.
- 07, 09 ve 90 için `nexus_vertical` boştur. 09 notu `Muhasebe teyidi bekliyor` dur. Geçerli dikeyler kimya, otomotiv, arac_muayene, akaryakit, enerji, tarim, mermer. Gölge ve kesinti kipi Nexus'tan okunmaz.
- `POST /v1/rule-requests` yalnız svc-nexus önerisi açar. Kaynak `NEXUS_ONERI`. Dört göz onaya düşer. Yayın ve yazma `403` `NEXUS_YAZMA`. Idempotency-Key ve `409` `BRM18_002` change-requests ile aynı çizgidedir. `correlation_id` istek, yanıt ve denetim kaydındadır.
