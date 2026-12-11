-- 0.1.151. Toplu aktarım: masraf merkezi ve özel kod listeleri. 0001-0070 durur.

ALTER TABLE aktarim_parti ADD COLUMN IF NOT EXISTS veri_seti text NOT NULL DEFAULT 'is_ortagi'
  CHECK (veri_seti IN ('is_ortagi', 'masraf_merkezi', 'ozel_kod'));

CREATE TABLE IF NOT EXISTS aktarim_kod (
  id text PRIMARY KEY,
  parti_id text NOT NULL REFERENCES aktarim_parti (id),
  veri_seti text NOT NULL CHECK (veri_seti IN ('masraf_merkezi', 'ozel_kod')),
  sira integer NOT NULL,
  firma_no text NOT NULL DEFAULT '',
  tur text NOT NULL DEFAULT '',
  kod text NOT NULL DEFAULT '',
  ad text NOT NULL DEFAULT '',
  ad_norm text NOT NULL DEFAULT '',
  aktif boolean,
  ham jsonb NOT NULL,
  sorunlar text[] NOT NULL DEFAULT '{}',
  durum text NOT NULL CHECK (durum IN ('TEMIZ', 'SORUNLU', 'ATLANDI')),
  guncelleyen text,
  guncelleme timestamptz
);

CREATE INDEX IF NOT EXISTS aktarim_kod_parti ON aktarim_kod (parti_id, durum);
CREATE INDEX IF NOT EXISTS aktarim_kod_kod ON aktarim_kod (veri_seti, tur, kod);
CREATE INDEX IF NOT EXISTS aktarim_kod_ad ON aktarim_kod (veri_seti, tur, ad_norm);

REVOKE ALL ON aktarim_kod FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON aktarim_kod TO mdorm_app;
