-- 0.1.157. Üretim ana verisinin asıl kayda geçişi: grup genelinde tekil kayıt + firma bağı.
-- 13 Aralık 2026 kararı. 0001-0075 durur.

CREATE TABLE IF NOT EXISTS uretim_firma_bag (
  tablo text NOT NULL CHECK (tablo IN ('product', 'bom_header', 'routing_header', 'fixed_asset')),
  hedef_id text NOT NULL,
  firma_no text NOT NULL,
  logo_kod text NOT NULL,
  logo_logicalref bigint,
  tur text NOT NULL DEFAULT '',
  aktif boolean,
  son_hareket date,
  birlestirme_adayi boolean NOT NULL DEFAULT false,
  aktarim_kod_id text,
  kayit timestamptz NOT NULL,
  kaydeden text NOT NULL,
  PRIMARY KEY (tablo, firma_no, logo_kod, tur)
);
CREATE INDEX IF NOT EXISTS uretim_firma_bag_hedef ON uretim_firma_bag (tablo, hedef_id);

REVOKE ALL ON uretim_firma_bag FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON uretim_firma_bag TO mdorm_app;

ALTER TABLE aktarim_kod DROP CONSTRAINT IF EXISTS aktarim_kod_durum_check;
ALTER TABLE aktarim_kod ADD CONSTRAINT aktarim_kod_durum_check CHECK (durum IN ('TEMIZ', 'SORUNLU', 'ATLANDI', 'TERFI'));
ALTER TABLE aktarim_kod ADD COLUMN IF NOT EXISTS hedef_id text;
