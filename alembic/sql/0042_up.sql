-- Veri Yönetimi kuyruğu ve doğrulama isteği. Kimlik düz metin saklanmaz.

CREATE TABLE steward_eslesme (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  diger_party_id text REFERENCES party (id),
  yeni_party_id text,
  aday_id text,
  durum text NOT NULL CHECK (durum IN ('BEKLIYOR', 'SAHIP', 'ONAY_BEKLIYOR', 'BIRLESTI', 'RED', 'BOLUNDU')),
  sahip text,
  oneren text,
  onaylayan text,
  neden text NOT NULL DEFAULT '',
  olusturma timestamptz NOT NULL,
  guncelleme timestamptz NOT NULL,
  CHECK (onaylayan IS NULL OR oneren IS NULL OR onaylayan <> oneren)
);

CREATE TABLE dogrulama_istek (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  tur text NOT NULL CHECK (tur IN ('VKN', 'TCKN', 'MERSIS', 'GIB')),
  kimlik_ozet text NOT NULL,
  ornek text NOT NULL DEFAULT '',
  durum text NOT NULL CHECK (durum IN ('BEKLIYOR', 'DOGRULANDI', 'ULASILAMADI')),
  saglayici text NOT NULL,
  olusturma timestamptz NOT NULL
);

GRANT SELECT, INSERT, UPDATE ON steward_eslesme, dogrulama_istek TO mdorm_app;
