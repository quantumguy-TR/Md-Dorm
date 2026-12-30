-- 0.1.179: Altın kayıt (veri) işareti (30.12.2026). Doğrulanmış ve eksiksiz iş ortağı kartı önce
-- kuralla ADAY olur, Ana Veri Birimi onaylayınca ONAYLANDI olur. Satırlar yalnız eklenir; güncel
-- durum kartın son satırıdır. altin_yasam (sözleşme/CLM yaşamı, finans kapısı) bu tablodan etkilenmez.
CREATE TABLE IF NOT EXISTS party_altin_isaret (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  durum text NOT NULL CHECK (durum IN ('ADAY', 'ONAYLANDI', 'REDDEDILDI', 'DUSTU')),
  sinif text NOT NULL CHECK (sinif IN ('TAM', 'UNVAN_FARKI')),
  kural text NOT NULL,
  kontrol jsonb NOT NULL,
  sicil_id text,
  aktor text NOT NULL,
  pozisyon text NOT NULL,
  neden text NOT NULL,
  zaman timestamptz NOT NULL,
  CHECK (durum NOT IN ('ONAYLANDI', 'REDDEDILDI') OR length(btrim(neden)) >= 3)
);
CREATE INDEX IF NOT EXISTS party_altin_isaret_party ON party_altin_isaret (party_id, zaman DESC, id DESC);

GRANT SELECT, INSERT ON party_altin_isaret TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON party_altin_isaret FROM mdorm_app;
