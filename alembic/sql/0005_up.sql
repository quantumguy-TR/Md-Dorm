-- 0.1.5 yaşam döngüsü. Katalog ve yasal süre eklenmez. MDM-F-006 MDM-F-007 MDM-F-009 MDM-F-014 MDM-F-016 MDM-F-022

ALTER TABLE product ADD COLUMN scope_sektor text[] NOT NULL DEFAULT '{}';
ALTER TABLE product ADD COLUMN scope_firma text[] NOT NULL DEFAULT '{}';

ALTER TABLE approval_task ADD COLUMN stage integer;
ALTER TABLE approval_task ADD COLUMN chain_role text;

ALTER TABLE merge_record ADD COLUMN prior_source_status text;
ALTER TABLE merge_record ADD COLUMN unmerged_by text;
ALTER TABLE merge_record ADD COLUMN unmerged_at timestamptz;

CREATE UNIQUE INDEX merge_open_source ON merge_record (source_id) WHERE status = 'ONAY_BEKLIYOR';

CREATE TABLE product_category (
  id text PRIMARY KEY,
  product_id text NOT NULL REFERENCES product (id),
  category_id text NOT NULL REFERENCES category (id),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL
);

CREATE TABLE product_hazard (
  id text PRIMARY KEY,
  product_id text NOT NULL REFERENCES product (id),
  un_number text NOT NULL,
  hazard_class text NOT NULL,
  recorded_at timestamptz NOT NULL,
  UNIQUE (product_id, un_number)
);

CREATE TABLE org_succession (
  id text PRIMARY KEY,
  predecessor_id text NOT NULL REFERENCES org_unit (id),
  successor_id text NOT NULL REFERENCES org_unit (id),
  valid_from date NOT NULL,
  recorded_at timestamptz NOT NULL,
  CHECK (predecessor_id <> successor_id)
);

CREATE TABLE field_card (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  field_name text NOT NULL,
  routine boolean NOT NULL,
  critical boolean NOT NULL,
  example boolean NOT NULL,
  note text NOT NULL,
  UNIQUE (entity_type, field_name)
);

CREATE TABLE retention_rule (
  id text PRIMARY KEY,
  data_class text NOT NULL UNIQUE,
  period_days integer,
  note text NOT NULL
);

CREATE TABLE legal_hold (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  entity_id text NOT NULL,
  reason text NOT NULL,
  placed_by text NOT NULL,
  placed_at timestamptz NOT NULL,
  released_at timestamptz,
  released_by text
);

CREATE TABLE destruction_certificate (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  entity_id text NOT NULL,
  method text NOT NULL,
  fields text[] NOT NULL,
  prev_hash char(64),
  row_hash char(64) NOT NULL,
  actor text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE access_audit (
  id text PRIMARY KEY,
  actor text NOT NULL,
  position_code text NOT NULL,
  object_ref text NOT NULL,
  masked boolean NOT NULL,
  detail jsonb NOT NULL,
  prev_hash char(64),
  row_hash char(64) NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE quality_score_record (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  entity_id text NOT NULL,
  score numeric NOT NULL,
  band text NOT NULL,
  weights jsonb NOT NULL,
  thresholds jsonb NOT NULL,
  source_note text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE quality_issue (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  entity_id text NOT NULL,
  status text NOT NULL,
  root_cause text NOT NULL,
  summary text NOT NULL,
  opened_by text NOT NULL,
  assignee text,
  verifier text,
  sla_due date,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL
);

CREATE TABLE external_fixture (
  id text PRIMARY KEY,
  source text NOT NULL,
  id_type text NOT NULL,
  id_value text NOT NULL,
  payload jsonb NOT NULL,
  example boolean NOT NULL,
  UNIQUE (source, id_type, id_value)
);

CREATE TABLE approval_chain_table (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  status text NOT NULL,
  example boolean NOT NULL,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE approval_chain_row (
  id text PRIMARY KEY,
  table_id text NOT NULL REFERENCES approval_chain_table (id),
  sort_no integer NOT NULL,
  sektor text,
  amount_gt numeric,
  parameter_code text,
  titles text[] NOT NULL
);

CREATE TRIGGER product_category_no_delete BEFORE DELETE ON product_category FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hazard_no_delete BEFORE DELETE ON product_hazard FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER succession_no_delete BEFORE DELETE ON org_succession FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER field_card_no_delete BEFORE DELETE ON field_card FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER retention_no_delete BEFORE DELETE ON retention_rule FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hold_no_delete BEFORE DELETE ON legal_hold FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER certificate_no_update BEFORE UPDATE OR DELETE ON destruction_certificate FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER certificate_no_truncate BEFORE TRUNCATE ON destruction_certificate FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER access_audit_no_update BEFORE UPDATE OR DELETE ON access_audit FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER access_audit_no_truncate BEFORE TRUNCATE ON access_audit FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER score_no_delete BEFORE DELETE ON quality_score_record FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER issue_no_delete BEFORE DELETE ON quality_issue FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER fixture_no_delete BEFORE DELETE ON external_fixture FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER chain_table_no_delete BEFORE DELETE ON approval_chain_table FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER chain_row_no_delete BEFORE DELETE ON approval_chain_row FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON
  product_category, product_hazard, org_succession, field_card, retention_rule,
  legal_hold, quality_issue, external_fixture, approval_chain_table, approval_chain_row
TO mdorm_app;
GRANT SELECT, INSERT ON destruction_certificate, access_audit, quality_score_record TO mdorm_app;
REVOKE DELETE, TRUNCATE ON
  product_category, product_hazard, org_succession, field_card, retention_rule,
  legal_hold, quality_issue, quality_score_record, external_fixture,
  approval_chain_table, approval_chain_row, destruction_certificate, access_audit
FROM mdorm_app;
REVOKE UPDATE ON destruction_certificate, access_audit, quality_score_record FROM mdorm_app;
