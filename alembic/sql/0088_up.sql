-- 0.1.186: kart türü düzeltmesi (31.12.2026). Logo aktarımında "şirket" diye gelen ama yalnız T.C. kimlik numarası
-- taşıyan kişi kartları için TÜZEL → GERÇEK önerisi. Yerel komut ADAY yazar; tüm kapsamlı Ana Veri Birimi gerekçeyle
-- onaylayınca kartın türü değişir (sürüm +1, entity_version, audit). Satırlar yalnız eklenir.
CREATE TABLE IF NOT EXISTS party_tur_duzeltme (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  durum text NOT NULL CHECK (durum IN ('ADAY', 'ONAYLANDI', 'REDDEDILDI')),
  eski_tur text NOT NULL CHECK (eski_tur IN ('TUZEL', 'GERCEK')),
  yeni_tur text NOT NULL CHECK (yeni_tur IN ('TUZEL', 'GERCEK')),
  sinif text NOT NULL,
  isaretler jsonb NOT NULL DEFAULT '{}'::jsonb,
  surum integer,
  aktor text NOT NULL,
  pozisyon text NOT NULL,
  neden text NOT NULL,
  zaman timestamptz NOT NULL,
  CHECK (eski_tur <> yeni_tur),
  CHECK (durum = 'ADAY' OR length(btrim(neden)) >= 3)
);
CREATE INDEX IF NOT EXISTS party_tur_duzeltme_party ON party_tur_duzeltme (party_id, zaman DESC, id DESC);

GRANT SELECT, INSERT ON party_tur_duzeltme TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON party_tur_duzeltme FROM mdorm_app;
