# MDORM 0.1.160.dev0 değişiklikleri

- Mükerrer eşleme eşikleri (kullanıcı kararı 14.12.2026, 0.1.159 ölçümüne dayanır). Göç `0077_esleme_esik`: `esleme_esik` tablosu, satırlar değiştirilemez, uygulama yalnız okur; yeni karar yeni göçle eklenir.
  - Tüzel kişi: pg_trgm benzerliği 0,85 ve üstü OTOMATIK_ONERI, 0,60-0,85 INCELEME, altı ESLESME_YOK. Otomatik öneri birleştirme değildir; kararı insan verir.
  - Gerçek kişi: unvan benzerliği kullanılmaz, sonuç KIMLIK_GEREKIR (eşleşme yalnız kimlik numarasıyla).
- `GET /v1/matches` eşik kararını döner; `POST /v1/matches/decide` kayıtlı eşikleri kullanır, çağrıda eşik (`auto`, `review`) verilirse 422 ESIK.
- Altın kayıt adayı unvan skoru artık pg_trgm benzerliğidir (eşik ölçümüyle aynı ölçek) ve her adaya `bant` eklenir. Öneri gövdesinde `esik` verilirse 422 ESIK (önce 409).
