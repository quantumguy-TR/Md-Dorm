-- Sözleşme entegrasyon taslağı. Mevcut contract_card düşürülmez.

ALTER TABLE contract_card ADD COLUMN company_party_id text;
UPDATE contract_card
SET company_party_id = party_a
WHERE company_party_id IS NULL
  AND EXISTS (SELECT 1 FROM party WHERE party.id = contract_card.party_a);

ALTER TABLE contract_clause ADD COLUMN library_code text;

CREATE TABLE contract_type (
  code text PRIMARY KEY,
  name_tr text NOT NULL,
  name_en text NOT NULL,
  party_roles jsonb NOT NULL,
  party_roles_text text NOT NULL,
  legal_basis text NOT NULL,
  catalog_version text NOT NULL,
  source_sha256 char(64) NOT NULL
);

CREATE TABLE clause_library (
  code text PRIMARY KEY,
  title_tr text NOT NULL,
  title_en text NOT NULL,
  control_text text NOT NULL,
  catalog_version text NOT NULL,
  source_sha256 char(64) NOT NULL
);

CREATE TABLE contract_type_clause (
  type_code text NOT NULL REFERENCES contract_type (code),
  clause_code text NOT NULL REFERENCES clause_library (code),
  software_control text NOT NULL,
  catalog_version text NOT NULL,
  PRIMARY KEY (type_code, clause_code)
);

CREATE TABLE representation_authority (
  id text PRIMARY KEY,
  company_party_id text NOT NULL REFERENCES party (id),
  valid_from timestamptz NOT NULL,
  valid_to timestamptz,
  signature_mode text NOT NULL CHECK (signature_mode IN ('TEK', 'MUSTEREK')),
  basis_ref text NOT NULL,
  basis_hash char(64) NOT NULL,
  source_version text NOT NULL,
  scope_note text NOT NULL,
  amount_limit numeric,
  currency char(3),
  contract_type text,
  scope_firma text[] NOT NULL,
  scope_sektor text[] NOT NULL,
  created_by text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE representation_member (
  authority_id text NOT NULL REFERENCES representation_authority (id),
  person_party_id text NOT NULL REFERENCES party (id),
  PRIMARY KEY (authority_id, person_party_id)
);

CREATE TABLE representation_cancel (
  authority_id text PRIMARY KEY REFERENCES representation_authority (id),
  cancelled_at timestamptz NOT NULL,
  cancelled_by text NOT NULL
);

CREATE TABLE material_source_code (
  id text PRIMARY KEY,
  source_system text NOT NULL,
  tenant text NOT NULL,
  code text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('MAL', 'HIZMET')),
  source_version text NOT NULL,
  scope_firma text[] NOT NULL,
  active boolean NOT NULL,
  UNIQUE (source_system, tenant, code, source_version)
);

CREATE TABLE contract_material_line (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  material_id text NOT NULL REFERENCES material_source_code (id),
  created_at timestamptz NOT NULL,
  UNIQUE (contract_id, material_id)
);

CREATE TABLE signature_snapshot (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  authority_id text NOT NULL,
  observed_at timestamptz NOT NULL,
  legal_at timestamptz NOT NULL,
  body jsonb NOT NULL,
  body_hash char(64) NOT NULL,
  sealed_by text NOT NULL
);

CREATE TABLE verification_observation (
  id text PRIMARY KEY,
  purpose text NOT NULL CHECK (purpose IN ('SIRKET', 'KISI')),
  provider text NOT NULL,
  status text NOT NULL,
  synthetic boolean NOT NULL,
  official_proof boolean NOT NULL DEFAULT false,
  evidence_hash char(64),
  reason_code text NOT NULL,
  observed_at timestamptz NOT NULL,
  subject_ref text NOT NULL,
  CHECK (official_proof = false)
);

CREATE TABLE integration_message (
  id text PRIMARY KEY,
  idempotency_key text NOT NULL,
  content_hash char(64) NOT NULL,
  source_sequence integer,
  correlation_id text NOT NULL,
  subject_ref text NOT NULL,
  status text NOT NULL,
  payload jsonb NOT NULL,
  received_at timestamptz NOT NULL
);

CREATE UNIQUE INDEX integration_message_key_hash ON integration_message (idempotency_key, content_hash);

CREATE OR REPLACE FUNCTION mdorm_snapshot_no_update() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'imza anı değiştirilemez' USING ERRCODE = '42501';
END;
$$;

CREATE TRIGGER signature_snapshot_no_update BEFORE UPDATE ON signature_snapshot
  FOR EACH ROW EXECUTE FUNCTION mdorm_snapshot_no_update();
CREATE TRIGGER signature_snapshot_no_delete BEFORE DELETE ON signature_snapshot
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER signature_snapshot_no_truncate BEFORE TRUNCATE ON signature_snapshot
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER representation_no_delete BEFORE DELETE ON representation_authority
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER representation_no_truncate BEFORE TRUNCATE ON representation_authority
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER material_code_no_delete BEFORE DELETE ON material_source_code
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER material_code_no_truncate BEFORE TRUNCATE ON material_source_code
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON
  representation_authority, representation_member, representation_cancel,
  material_source_code, contract_material_line, verification_observation, integration_message,
  contract_type, clause_library, contract_type_clause
TO mdorm_app;
GRANT SELECT, INSERT ON signature_snapshot TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON signature_snapshot FROM mdorm_app;
REVOKE DELETE, TRUNCATE ON
  representation_authority, representation_member, representation_cancel,
  material_source_code, contract_material_line, verification_observation, integration_message,
  contract_type, clause_library, contract_type_clause
FROM mdorm_app;
