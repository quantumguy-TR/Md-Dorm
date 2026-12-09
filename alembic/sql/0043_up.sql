-- CloudEvents outbox ve izleme. Uç kapalıdır. Gerçek kişi izlemesi bu tabloda yoktur.

CREATE TABLE olay_uc (
  id text PRIMARY KEY,
  url text NOT NULL,
  aktif boolean NOT NULL DEFAULT false,
  olusturma timestamptz NOT NULL
);

CREATE TABLE olay_kutu (
  id text PRIMARY KEY,
  tip text NOT NULL,
  konu text,
  govde jsonb NOT NULL,
  durum text NOT NULL CHECK (durum IN ('BEKLIYOR', 'GONDERILDI', 'OLU')),
  deneme integer NOT NULL DEFAULT 0,
  sonraki timestamptz NOT NULL,
  son_hata text,
  olusturma timestamptz NOT NULL
);

CREATE INDEX olay_kutu_bekleyen ON olay_kutu (sonraki) WHERE durum = 'BEKLIYOR';

CREATE TABLE izleme_kaynak (
  party_id text PRIMARY KEY REFERENCES party (id),
  yetkili_ozet text NOT NULL,
  adres_ozet text NOT NULL,
  faaliyet text NOT NULL,
  konkordato text NOT NULL
);

CREATE TABLE izleme_anlik (
  party_id text PRIMARY KEY REFERENCES party (id),
  yetkili_ozet text NOT NULL,
  adres_ozet text NOT NULL,
  faaliyet text NOT NULL,
  konkordato text NOT NULL,
  alindi timestamptz NOT NULL
);

CREATE TABLE izleme_uyari (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  alan text NOT NULL,
  onceki text NOT NULL,
  yeni text NOT NULL,
  zaman timestamptz NOT NULL
);

GRANT SELECT, INSERT, UPDATE ON olay_uc, olay_kutu, izleme_kaynak, izleme_anlik TO mdorm_app;
GRANT SELECT, INSERT ON izleme_uyari TO mdorm_app;
REVOKE UPDATE ON izleme_uyari FROM mdorm_app;
