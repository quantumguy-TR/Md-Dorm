CREATE TABLE apivom_evidence (
  id text PRIMARY KEY,
  party_id text,
  card text NOT NULL,
  provider text NOT NULL,
  route text NOT NULL,
  purpose text NOT NULL,
  observed_at timestamptz NOT NULL,
  response_sha256 char(64) NOT NULL,
  cached boolean NOT NULL,
  charged boolean NOT NULL,
  charge_minor text,
  cost_usd numeric(12, 4) NOT NULL DEFAULT 0,
  upstream_status integer,
  synthetic boolean NOT NULL,
  official_proof boolean NOT NULL DEFAULT false,
  masked_body jsonb NOT NULL,
  CHECK (official_proof = false)
);

CREATE TABLE apivom_nace (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  nace_code text NOT NULL,
  primary_activity boolean,
  raw jsonb NOT NULL
);

CREATE TABLE apivom_address (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  raw jsonb NOT NULL
);

CREATE TABLE apivom_capital (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  amount_text text,
  raw jsonb NOT NULL
);

CREATE TABLE apivom_branch (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  mersis_no text,
  raw jsonb NOT NULL
);

CREATE TABLE apivom_bankruptcy (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  present boolean NOT NULL,
  raw jsonb NOT NULL
);

CREATE TABLE apivom_gazette (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  content_sha256 char(64) NOT NULL,
  byte_length integer NOT NULL,
  official_proof boolean NOT NULL DEFAULT false,
  CHECK (official_proof = false)
);

CREATE TABLE apivom_representation_proposal (
  id text PRIMARY KEY,
  evidence_id text NOT NULL REFERENCES apivom_evidence (id),
  party_id text,
  status text NOT NULL DEFAULT 'BEKLIYOR',
  summary text NOT NULL,
  scope_note text,
  approval_task_id text,
  CHECK (status IN ('BEKLIYOR', 'ONAY', 'RED'))
);

CREATE TABLE apivom_budget_day (
  day date PRIMARY KEY,
  spent_usd numeric(12, 4) NOT NULL DEFAULT 0
);

CREATE TRIGGER apivom_evidence_no_update BEFORE UPDATE ON apivom_evidence FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_evidence_no_delete BEFORE DELETE ON apivom_evidence FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_evidence_no_truncate BEFORE TRUNCATE ON apivom_evidence FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_update BEFORE UPDATE ON apivom_gazette FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_delete BEFORE DELETE ON apivom_gazette FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_gazette_no_truncate BEFORE TRUNCATE ON apivom_gazette FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER apivom_nace_no_delete BEFORE DELETE ON apivom_nace FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_nace_no_truncate BEFORE TRUNCATE ON apivom_nace FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_address_no_delete BEFORE DELETE ON apivom_address FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_address_no_truncate BEFORE TRUNCATE ON apivom_address FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_capital_no_delete BEFORE DELETE ON apivom_capital FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_capital_no_truncate BEFORE TRUNCATE ON apivom_capital FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_branch_no_delete BEFORE DELETE ON apivom_branch FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_branch_no_truncate BEFORE TRUNCATE ON apivom_branch FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_bankruptcy_no_delete BEFORE DELETE ON apivom_bankruptcy FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_bankruptcy_no_truncate BEFORE TRUNCATE ON apivom_bankruptcy FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_representation_proposal_no_delete BEFORE DELETE ON apivom_representation_proposal FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_representation_proposal_no_truncate BEFORE TRUNCATE ON apivom_representation_proposal FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_budget_day_no_delete BEFORE DELETE ON apivom_budget_day FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_budget_day_no_truncate BEFORE TRUNCATE ON apivom_budget_day FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT ON apivom_evidence, apivom_gazette TO mdorm_app;
GRANT SELECT, INSERT, UPDATE ON
  apivom_nace, apivom_address, apivom_capital, apivom_branch,
  apivom_bankruptcy, apivom_representation_proposal, apivom_budget_day
TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON apivom_evidence, apivom_gazette FROM mdorm_app;
REVOKE DELETE, TRUNCATE ON
  apivom_nace, apivom_address, apivom_capital, apivom_branch,
  apivom_bankruptcy, apivom_representation_proposal, apivom_budget_day
FROM mdorm_app;
