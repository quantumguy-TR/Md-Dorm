-- Maliyet tasarımı kataloğu (14 Aralık 2026). Kaynak: "Grup Maliyet Tekniği ve Kontrol Yapısı:
-- Canlı + Öngörücü Maliyet" (5 Kasım 2026, not 71). Satırlar yalnız eklenir; bir öğenin yeni hâli
-- aynı kodla daha büyük sürüm olarak eklenir, güncel olan en büyük sürümdür.
CREATE TABLE IF NOT EXISTS maliyet_tasarim (
  id text PRIMARY KEY,
  kod text NOT NULL,
  surum integer NOT NULL CHECK (surum >= 1),
  tur text NOT NULL CHECK (tur IN ('KATMAN', 'SAPMA', 'ANA_VERI', 'KURAL', 'IS_KOLU', 'KPI', 'GEREKSINIM', 'FIYAT', 'KARAR')),
  ust_kod text NOT NULL DEFAULT '',
  sira integer NOT NULL DEFAULT 0,
  ad text NOT NULL,
  aciklama text NOT NULL DEFAULT '',
  sahip text NOT NULL DEFAULT '',
  ayrinti jsonb NOT NULL DEFAULT '{}'::jsonb,
  kaynak text NOT NULL,
  durum text NOT NULL CHECK (durum IN ('TASLAK', 'ONAYLI', 'KALDIRILDI')),
  kaydeden text NOT NULL,
  kayit_zamani timestamptz NOT NULL,
  UNIQUE (kod, surum)
);
CREATE INDEX IF NOT EXISTS maliyet_tasarim_tur ON maliyet_tasarim (tur, sira);

DROP TRIGGER IF EXISTS maliyet_tasarim_no_update ON maliyet_tasarim;
CREATE TRIGGER maliyet_tasarim_no_update BEFORE UPDATE OR DELETE ON maliyet_tasarim FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS maliyet_tasarim_no_truncate ON maliyet_tasarim;
CREATE TRIGGER maliyet_tasarim_no_truncate BEFORE TRUNCATE ON maliyet_tasarim FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON maliyet_tasarim FROM PUBLIC;
GRANT SELECT, INSERT ON maliyet_tasarim TO mdorm_app;
