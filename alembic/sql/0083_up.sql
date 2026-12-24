-- Ürün teknik bilgisi (24 Aralık 2026). Kaynak: ürün sahibi birimin teknik bilgi formları (TDS) ve
-- güvenlik bilgi formları (GBF). İlk veri: Klor-Alkali dört ürünü (FRM-93..96, GBF-4506..4510).
-- Ürün Logo kart koduyla (firma içinde) anılır; asıl ürün kaydı açılmış olması şart değildir.
-- Satırlar yalnız eklenir; bir satırın yeni hâli aynı anahtarla daha büyük sürüm olarak eklenir.
CREATE TABLE IF NOT EXISTS urun_teknik (
  id text PRIMARY KEY,
  firma text NOT NULL,
  urun_kodu text NOT NULL,
  anahtar text NOT NULL,
  surum integer NOT NULL CHECK (surum >= 1),
  tur text NOT NULL CHECK (tur IN ('URUN', 'KIMLIK', 'TEHLIKE', 'SPEK', 'BELGE', 'KURAL')),
  sira integer NOT NULL DEFAULT 0,
  ad text NOT NULL,
  ayrinti jsonb NOT NULL DEFAULT '{}'::jsonb,
  kaynak text NOT NULL,
  durum text NOT NULL CHECK (durum IN ('TASLAK', 'ONAYLI', 'KALDIRILDI')),
  kaydeden text NOT NULL,
  kayit_zamani timestamptz NOT NULL,
  UNIQUE (firma, urun_kodu, anahtar, surum)
);
CREATE INDEX IF NOT EXISTS urun_teknik_urun ON urun_teknik (firma, urun_kodu, tur, sira);

DROP TRIGGER IF EXISTS urun_teknik_no_update ON urun_teknik;
CREATE TRIGGER urun_teknik_no_update BEFORE UPDATE OR DELETE ON urun_teknik FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS urun_teknik_no_truncate ON urun_teknik;
CREATE TRIGGER urun_teknik_no_truncate BEFORE TRUNCATE ON urun_teknik FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON urun_teknik FROM PUBLIC;
GRANT SELECT, INSERT ON urun_teknik TO mdorm_app;
