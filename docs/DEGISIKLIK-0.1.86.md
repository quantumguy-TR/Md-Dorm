# MDORM 0.1.86.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.85 durur.

- Maske izin listesi anahtar adına değil tam yola bakar. Kişi grubundaki `Kod`, `Durumu`, `Il` ve benzeri alanlar her derinlikte kapanır.
- Kanıt yazılamayan `HATA` yanıtında `kanit_id` boştur. `GET /api/v1/taraf/{party_id}/dogrulama/son` kayıt yoksa `404` döner.
- Sağlayıcı zaman aşımı ile yeniden denemenin çarpımı ayırma süresinden kısa olmalıdır. Açılış uygunsuz değeri reddeder.
- `correlation` ara katmanı veritabanı işini iş parçacığına bırakır.
- Bütçe doluyken ücretsiz önbellek varsayılan olarak 30 günden eskiyse `429 BUTCE` döner. Sınır `MDORM_APIVOM_CACHE_MAX_AGE_DAYS` ile değişir.
