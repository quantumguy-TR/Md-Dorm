-- 0.1.150. Toplu aktarım: kaynak sistemlerden gelen ana veri ara tabloya yazılır,
-- temizlik MD-DORM'da yapılır, temiz satır asıl kayda terfi eder. 0001-0069 durur.

CREATE TABLE IF NOT EXISTS aktarim_parti (
  id text PRIMARY KEY,
  kaynak text NOT NULL,
  dosya text NOT NULL,
  dosya_ozet text NOT NULL,
  satir_sayisi integer NOT NULL,
  yukleyen text NOT NULL,
  durum text NOT NULL CHECK (durum IN ('YUKLENDI', 'KAPANDI')),
  olusturma timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS aktarim_satir (
  id text PRIMARY KEY,
  parti_id text NOT NULL REFERENCES aktarim_parti (id),
  sira integer NOT NULL,
  kaynak_anahtar text NOT NULL DEFAULT '',
  firma_no text NOT NULL DEFAULT '',
  sektor text NOT NULL DEFAULT '',
  tur text NOT NULL DEFAULT '' CHECK (tur IN ('', 'TUZEL', 'GERCEK')),
  unvan text NOT NULL DEFAULT '',
  unvan_norm text NOT NULL DEFAULT '',
  vkn text NOT NULL DEFAULT '',
  tckn text NOT NULL DEFAULT '',
  mersis text NOT NULL DEFAULT '',
  diger jsonb NOT NULL DEFAULT '{}'::jsonb,
  ham jsonb NOT NULL,
  sorunlar text[] NOT NULL DEFAULT '{}',
  durum text NOT NULL CHECK (durum IN ('TEMIZ', 'SORUNLU', 'TERFI', 'ATLANDI')),
  party_id text,
  guncelleyen text,
  guncelleme timestamptz
);

CREATE INDEX IF NOT EXISTS aktarim_satir_parti ON aktarim_satir (parti_id, durum);
CREATE INDEX IF NOT EXISTS aktarim_satir_vkn ON aktarim_satir (vkn) WHERE vkn <> '';
CREATE INDEX IF NOT EXISTS aktarim_satir_tckn ON aktarim_satir (tckn) WHERE tckn <> '';
CREATE INDEX IF NOT EXISTS aktarim_satir_unvan ON aktarim_satir (unvan_norm);

REVOKE ALL ON aktarim_parti, aktarim_satir FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON aktarim_parti, aktarim_satir TO mdorm_app;
