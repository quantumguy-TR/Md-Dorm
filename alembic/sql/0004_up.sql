-- Ek alanlar. İş kataloğu boş bırakılır. MDM-F-005 MDM-F-008 MDM-F-016 MDM-F-029 MDM-F-030

CREATE TABLE configurable_value (
  list_code text NOT NULL,
  value_code text NOT NULL,
  label text NOT NULL,
  PRIMARY KEY (list_code, value_code)
);

CREATE TABLE product (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  status text NOT NULL,
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL
);

CREATE TABLE packaging (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  status text NOT NULL
);

CREATE TABLE sku (
  id text PRIMARY KEY,
  product_id text NOT NULL REFERENCES product (id),
  packaging_id text NOT NULL REFERENCES packaging (id),
  code text NOT NULL UNIQUE,
  status text NOT NULL
);

CREATE TABLE org_unit (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  status text NOT NULL,
  version integer NOT NULL,
  parent_id text,
  managerial jsonb NOT NULL DEFAULT '{}'::jsonb,
  legal jsonb NOT NULL DEFAULT '{}'::jsonb,
  financial jsonb NOT NULL DEFAULT '{}'::jsonb,
  physical jsonb NOT NULL DEFAULT '{}'::jsonb,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL
);

CREATE TABLE location (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  city text NOT NULL,
  district text NOT NULL,
  neighborhood text,
  street text,
  building text,
  postal_code text,
  status text NOT NULL
);

CREATE TABLE contract_card (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  party_a text NOT NULL,
  party_b text NOT NULL,
  type_code text NOT NULL,
  status text NOT NULL,
  gate1 text NOT NULL,
  gate2 text NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  version integer NOT NULL
);

CREATE TABLE contract_clause (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  clause_no text NOT NULL,
  quote_sha256 char(64) NOT NULL,
  excerpt text NOT NULL
);

CREATE TABLE merge_record (
  id text PRIMARY KEY,
  survivor_id text NOT NULL,
  source_id text NOT NULL,
  status text NOT NULL,
  requested_by text NOT NULL,
  approved_by text,
  reason text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE consumer_inbox (
  message_id text PRIMARY KEY,
  consumed_at timestamptz NOT NULL
);

CREATE TABLE dead_letter (
  id text PRIMARY KEY,
  message_id text NOT NULL,
  reason text NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE category (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  level integer NOT NULL CHECK (level BETWEEN 1 AND 4),
  parent_id text REFERENCES category (id),
  sector_code text,
  status text NOT NULL,
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL
);

CREATE TABLE logo_org_map (
  id text PRIMARY KEY,
  org_id text NOT NULL REFERENCES org_unit (id),
  firma_no text NOT NULL,
  workplace text,
  department text,
  factory text,
  warehouse text,
  cost_center text,
  UNIQUE (org_id, firma_no)
);

CREATE TABLE customer_pack_spec (
  id text PRIMARY KEY,
  party_id text NOT NULL,
  sku_id text NOT NULL REFERENCES sku (id),
  label text NOT NULL,
  UNIQUE (party_id, sku_id)
);

CREATE TRIGGER product_no_delete BEFORE DELETE ON product FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER product_no_truncate BEFORE TRUNCATE ON product FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER packaging_no_delete BEFORE DELETE ON packaging FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER sku_no_delete BEFORE DELETE ON sku FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER org_no_delete BEFORE DELETE ON org_unit FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER location_no_delete BEFORE DELETE ON location FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_no_delete BEFORE DELETE ON contract_card FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER clause_no_delete BEFORE DELETE ON contract_clause FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER merge_no_delete BEFORE DELETE ON merge_record FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER category_no_delete BEFORE DELETE ON category FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER category_no_truncate BEFORE TRUNCATE ON category FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER logo_map_no_delete BEFORE DELETE ON logo_org_map FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER packspec_no_delete BEFORE DELETE ON customer_pack_spec FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER inbox_no_delete BEFORE DELETE ON consumer_inbox FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER dlq_no_delete BEFORE DELETE ON dead_letter FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();

GRANT SELECT, INSERT, UPDATE ON product, packaging, sku, org_unit, location, contract_card, contract_clause, merge_record, configurable_value, category, logo_org_map, customer_pack_spec TO mdorm_app;
GRANT SELECT, INSERT ON consumer_inbox, dead_letter TO mdorm_app;
REVOKE DELETE, TRUNCATE ON product, packaging, sku, org_unit, location, contract_card, contract_clause, merge_record, configurable_value, category, logo_org_map, customer_pack_spec, consumer_inbox, dead_letter FROM mdorm_app;
REVOKE UPDATE ON consumer_inbox, dead_letter FROM mdorm_app;
