-- Ticaret, banka, marka, lokasyon, lojistik, gümrük ve kalite. Silme yok.

ALTER TABLE party_role DROP CONSTRAINT party_role_role_type_check;
ALTER TABLE party_role ADD CONSTRAINT party_role_role_type_check CHECK (role_type IN (
  'MUSTERI', 'TEDARIKCI', 'LOJISTIK', 'BANKA', 'KAMU',
  'BAYI', 'OEM', 'GUMRUK_MUSAVIRI',
  'LOJISTIK_KARGO', 'LOJISTIK_NAKLIYE', 'LOJISTIK_NAVLUN', 'LOJISTIK_DEPO',
  'LOJISTIK_SATINALMA', 'LOJISTIK_SATIS'
));

ALTER TABLE location ADD COLUMN location_kind text NOT NULL DEFAULT 'DIGER';
ALTER TABLE location ADD COLUMN party_id text REFERENCES party (id);
ALTER TABLE location ADD COLUMN org_unit_id text REFERENCES org_unit (id);
ALTER TABLE location ADD CONSTRAINT location_kind_check CHECK (location_kind IN ('DIGER', 'AKARYAKIT', 'GES'));

CREATE TABLE bank_master (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  name text NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE collection_channel (
  id text PRIMARY KEY,
  bank_id text REFERENCES bank_master (id),
  party_id text REFERENCES party (id),
  kind text NOT NULL CHECK (kind IN ('ONLINE', 'POS', 'DBS')),
  name text NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE cash_position (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  reference_code text NOT NULL,
  currency char(3) NOT NULL,
  note text NOT NULL DEFAULT 'sentetik referans, kasa bakiyesi degildir',
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE cost_snapshot (
  id text PRIMARY KEY,
  party_id text REFERENCES party (id),
  title text NOT NULL,
  amount numeric(18, 2) NOT NULL,
  currency char(3) NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE price_node (
  id text PRIMARY KEY,
  parent_id text REFERENCES price_node (id),
  code text NOT NULL,
  title text NOT NULL,
  amount numeric(18, 2),
  currency char(3),
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE brand (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  name text NOT NULL UNIQUE,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE brand_link (
  id text PRIMARY KEY,
  brand_id text NOT NULL REFERENCES brand (id),
  org_unit_id text REFERENCES org_unit (id),
  party_id text REFERENCES party (id),
  contract_id text REFERENCES contract_card (id),
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE logistics_service (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  kind text NOT NULL CHECK (kind IN ('KARGO', 'NAKLIYE', 'NAVLUN', 'DEPO_ICI', 'SATINALMA', 'SATIS')),
  title text NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE customs_file (
  id text PRIMARY KEY,
  direction text NOT NULL CHECK (direction IN ('ITHALAT', 'IHRACAT')),
  broker_party_id text NOT NULL REFERENCES party (id),
  gtip_code text NOT NULL,
  material_code text,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE quality_standard (
  id text PRIMARY KEY,
  party_id text REFERENCES party (id),
  org_unit_id text REFERENCES org_unit (id),
  location_id text REFERENCES location (id),
  standard_code text NOT NULL,
  expires_on date NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

INSERT INTO brand (id, code, name, status, version, valid_from, recorded_at, requested_by, requested_by_position)
VALUES
  ('marka-tuvturk', 'TUVTURK', 'Tuvtürk', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-shell', 'SHELL', 'Shell', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-total', 'TOTAL', 'Total', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-byd', 'BYD', 'BYD', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-jaecco', 'JAECCO', 'Jaecco', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-fiat', 'FIAT', 'FIAT', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-jeep', 'JEEP', 'Jeep', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-alfa', 'ALFA_ROMEO', 'Alfa Romeo', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-opel', 'OPEL', 'Opel', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-citroen', 'CITROEN', 'Citroen', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-ds', 'DS', 'DS', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG'),
  ('marka-peugeot', 'PEUGEOT', 'Peugeot', 'ONAYLI', 1, '2026-01-01', '2026-01-01T00:00:00Z', 'katalog', 'KATALOG');

CREATE TRIGGER bank_master_no_delete BEFORE DELETE ON bank_master FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bank_master_no_truncate BEFORE TRUNCATE ON bank_master FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER collection_channel_no_delete BEFORE DELETE ON collection_channel FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER collection_channel_no_truncate BEFORE TRUNCATE ON collection_channel FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER cash_position_no_delete BEFORE DELETE ON cash_position FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER cash_position_no_truncate BEFORE TRUNCATE ON cash_position FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER cost_snapshot_no_delete BEFORE DELETE ON cost_snapshot FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER cost_snapshot_no_truncate BEFORE TRUNCATE ON cost_snapshot FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER price_node_no_delete BEFORE DELETE ON price_node FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER price_node_no_truncate BEFORE TRUNCATE ON price_node FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER brand_no_delete BEFORE DELETE ON brand FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER brand_no_truncate BEFORE TRUNCATE ON brand FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER brand_link_no_delete BEFORE DELETE ON brand_link FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER brand_link_no_truncate BEFORE TRUNCATE ON brand_link FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER logistics_service_no_delete BEFORE DELETE ON logistics_service FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER logistics_service_no_truncate BEFORE TRUNCATE ON logistics_service FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER customs_file_no_delete BEFORE DELETE ON customs_file FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER customs_file_no_truncate BEFORE TRUNCATE ON customs_file FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER quality_standard_no_delete BEFORE DELETE ON quality_standard FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER quality_standard_no_truncate BEFORE TRUNCATE ON quality_standard FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON
  bank_master, collection_channel, cash_position, cost_snapshot, price_node, brand, brand_link,
  logistics_service, customs_file, quality_standard
TO mdorm_app;
REVOKE DELETE, TRUNCATE ON
  bank_master, collection_channel, cash_position, cost_snapshot, price_node, brand, brand_link,
  logistics_service, customs_file, quality_standard
FROM mdorm_app;
