-- 0.1.185: KYB unvan adayı (30.12.2026). Vergi numarasıyla fraud.com'da bulunamayan tüzel kart için unvanla bulunup
-- MERSİS numarasıyla ücretsiz doğrulanan aday kayıt. Adayın bayrak ve bandı kartın sicilini ETKİLEMEZ; Ana Veri Birimi
-- gerekçeyle onaylayınca kartın KYB sicil satırı yazılır. Satırlar yalnız eklenir; güncel durum kartın son satırıdır.
CREATE TABLE IF NOT EXISTS party_kyb_aday (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  durum text NOT NULL CHECK (durum IN ('ADAY', 'ONAYLANDI', 'REDDEDILDI')),
  mersis_no text NOT NULL,
  aday_unvan text NOT NULL,
  aday_vergi_no text NOT NULL DEFAULT '',
  benzerlik numeric(5, 2),
  yontem text NOT NULL,
  isaretler jsonb NOT NULL DEFAULT '{}'::jsonb,
  sirket jsonb NOT NULL,
  sicil_id text,
  aktor text NOT NULL,
  pozisyon text NOT NULL,
  neden text NOT NULL,
  zaman timestamptz NOT NULL,
  CHECK (durum = 'ADAY' OR length(btrim(neden)) >= 3)
);
CREATE INDEX IF NOT EXISTS party_kyb_aday_party ON party_kyb_aday (party_id, zaman DESC, id DESC);

GRANT SELECT, INSERT ON party_kyb_aday TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON party_kyb_aday FROM mdorm_app;
