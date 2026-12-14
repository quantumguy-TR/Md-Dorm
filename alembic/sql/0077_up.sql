-- 0.1.160. Mükerrer eşleme eşikleri (14 Aralık 2026 kullanıcı kararı, 0.1.159 ölçümüne dayanır).
-- Benzerlik ölçüsü pg_trgm similarity (normalize unvan). Ölçümle aynı ölçek.
-- TUZEL: otomatik öneri 0,85 (ölçümde yanlış eşlerin %0,6'sı geçti), inceleme 0,60.
-- GERCEK: unvan benzerliği ayırt etmiyor (0,95'te bile yanlışların %12,6'sı geçti);
--   eşik yok, gerçek kişi yalnız kimlik numarasıyla eşleşir.
-- Satırlar değiştirilemez; güncel eşik türün son satırıdır. Yeni karar yeni göçle eklenir.
-- Otomatik öneri birleştirme değildir: kaydı yalnız aday listesine koyar, karar insanda.

CREATE TABLE IF NOT EXISTS esleme_esik (
  id text PRIMARY KEY,
  tur text NOT NULL CHECK (tur IN ('TUZEL', 'GERCEK')),
  olcu text NOT NULL CHECK (olcu = 'PG_TRGM_SIMILARITY'),
  otomatik numeric,
  inceleme numeric,
  yalniz_kimlik boolean NOT NULL,
  karar_kaynagi text NOT NULL CHECK (length(btrim(karar_kaynagi)) >= 10),
  olcum_ozeti jsonb NOT NULL DEFAULT '{}'::jsonb,
  zaman timestamptz NOT NULL,
  kaydeden text NOT NULL,
  CHECK (
    (yalniz_kimlik AND otomatik IS NULL AND inceleme IS NULL)
    OR (NOT yalniz_kimlik AND inceleme > 0 AND otomatik <= 1 AND otomatik > inceleme)
  )
);
CREATE INDEX IF NOT EXISTS esleme_esik_tur ON esleme_esik (tur, zaman DESC);

DROP TRIGGER IF EXISTS esleme_esik_no_update ON esleme_esik;
CREATE TRIGGER esleme_esik_no_update BEFORE UPDATE OR DELETE ON esleme_esik FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS esleme_esik_no_truncate ON esleme_esik;
CREATE TRIGGER esleme_esik_no_truncate BEFORE TRUNCATE ON esleme_esik FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON esleme_esik FROM PUBLIC;
GRANT SELECT ON esleme_esik TO mdorm_app;

INSERT INTO esleme_esik (id, tur, olcu, otomatik, inceleme, yalniz_kimlik, karar_kaynagi, olcum_ozeti, zaman, kaydeden)
VALUES
  ('ESIK-20261214-TUZEL', 'TUZEL', 'PG_TRGM_SIMILARITY', 0.85, 0.60, false,
   'Kullanıcı kararı 14.12.2026 (eşik kartı: Tüzel 0,85 ve 0,60; kişi kimlikle). Ölçüm 0.1.159, 13.12.2026.',
   '{"dogru_es": 3553, "zor_yanlis_es": 5000, "0.60": {"dogru": 0.588, "yanlis": 0.348}, "0.85": {"dogru": 0.145, "yanlis": 0.006}}'::jsonb,
   '2026-12-14T04:22:13Z', 'goc-0077'),
  ('ESIK-20261214-GERCEK', 'GERCEK', 'PG_TRGM_SIMILARITY', NULL, NULL, true,
   'Kullanıcı kararı 14.12.2026 (eşik kartı: Tüzel 0,85 ve 0,60; kişi kimlikle). Ölçüm 0.1.159, 13.12.2026.',
   '{"dogru_es": 1511, "zor_yanlis_es": 5000, "0.95": {"dogru": 0.016, "yanlis": 0.126}}'::jsonb,
   '2026-12-14T04:22:13Z', 'goc-0077')
ON CONFLICT (id) DO NOTHING;
