-- 0.1.6. Önek, eşik ve Logo sütunu eklenmez. MDM-F-005 MDM-F-011 MDM-F-022 MDM-I-003 MDM-I-018 MDM-N-013

CREATE TABLE gtin_prefix (
  id text PRIMARY KEY,
  prefix text NOT NULL UNIQUE,
  item_width integer NOT NULL,
  example boolean NOT NULL,
  note text NOT NULL
);

CREATE TABLE gtin_assignment (
  id text PRIMARY KEY,
  product_id text NOT NULL REFERENCES product (id),
  gtin text NOT NULL UNIQUE,
  prefix text NOT NULL,
  serial text NOT NULL,
  example boolean NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE dsar_request (
  id text PRIMARY KEY,
  party_id text,
  received_at timestamptz NOT NULL,
  deadline_at timestamptz NOT NULL,
  status text NOT NULL,
  identity_proof_ref text,
  opened_by text NOT NULL,
  reviewer text,
  action text,
  reason text,
  closed_at timestamptz,
  source_note text NOT NULL
);

CREATE TABLE logo_field_map (
  id text PRIMARY KEY,
  source_object text NOT NULL,
  source_field text NOT NULL,
  mdorm_field text NOT NULL,
  example boolean NOT NULL,
  UNIQUE (source_object, source_field)
);

CREATE TABLE logo_fixture (
  id text PRIMARY KEY,
  kind text NOT NULL,
  name text NOT NULL UNIQUE,
  payload jsonb NOT NULL,
  example boolean NOT NULL
);

CREATE TRIGGER gtin_prefix_no_delete BEFORE DELETE ON gtin_prefix FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER gtin_assignment_no_delete BEFORE DELETE ON gtin_assignment FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER dsar_no_delete BEFORE DELETE ON dsar_request FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER logo_map_no_delete BEFORE DELETE ON logo_field_map FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER logo_fixture_no_delete BEFORE DELETE ON logo_fixture FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON gtin_prefix, gtin_assignment, dsar_request, logo_field_map, logo_fixture TO mdorm_app;
REVOKE DELETE, TRUNCATE ON gtin_prefix, gtin_assignment, dsar_request, logo_field_map, logo_fixture FROM mdorm_app;
