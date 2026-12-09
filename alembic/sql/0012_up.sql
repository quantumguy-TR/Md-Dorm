-- Sözleşme merkezli hukuk ve finansal enstrümanlar. Silme yok.

CREATE TABLE finance_instrument (
  id text PRIMARY KEY,
  kind text NOT NULL CHECK (kind IN ('TEMINAT_MEKTUBU', 'IPOTEK', 'CEK', 'SENET')),
  party_id text NOT NULL REFERENCES party (id),
  bank_party_id text REFERENCES party (id),
  contract_id text REFERENCES contract_card (id),
  reference_code text NOT NULL,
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

CREATE TABLE contract_obligation (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  kind text NOT NULL CHECK (kind IN ('SLA', 'CEZAI_SART', 'FIYAT')),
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

CREATE TABLE contract_collateral_link (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  instrument_id text NOT NULL REFERENCES finance_instrument (id),
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  UNIQUE (contract_id, instrument_id),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE contract_critical_date (
  id text PRIMARY KEY,
  contract_id text NOT NULL REFERENCES contract_card (id),
  kind text NOT NULL CHECK (kind IN ('YENILEME', 'FESIH', 'IHBAR')),
  anchor_on date NOT NULL,
  notice_days integer NOT NULL CHECK (notice_days >= 0),
  deadline date NOT NULL,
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

CREATE TABLE license_permit (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  org_unit_id text REFERENCES org_unit (id),
  location_id text REFERENCES location (id),
  kind text NOT NULL CHECK (kind IN ('EPDK', 'CEVRE', 'ISLETME')),
  reference_code text NOT NULL,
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

CREATE TABLE authority_document (
  id text PRIMARY KEY,
  authority_id text NOT NULL REFERENCES representation_authority (id),
  kind text NOT NULL CHECK (kind IN ('IMZA_SIRKULERI', 'VEKALETNAME')),
  reference_code text NOT NULL,
  issued_on date NOT NULL,
  expires_on date,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (expires_on IS NULL OR expires_on >= issued_on),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE kvkk_verbis (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  registry_ref text NOT NULL,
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

CREATE TABLE kvkk_processor_agreement (
  id text PRIMARY KEY,
  controller_party_id text NOT NULL REFERENCES party (id),
  processor_party_id text NOT NULL REFERENCES party (id),
  contract_id text REFERENCES contract_card (id),
  verbis_id text REFERENCES kvkk_verbis (id),
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (controller_party_id <> processor_party_id),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE legal_dispute (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  contract_id text REFERENCES contract_card (id),
  kind text NOT NULL CHECK (kind IN ('DAVA', 'ICRA', 'UYUSMAZLIK')),
  reference_code text NOT NULL,
  opened_on date NOT NULL,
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

CREATE TABLE intellectual_property (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  kind text NOT NULL CHECK (kind IN ('MARKA', 'FIKRI')),
  title text NOT NULL,
  registry_ref text NOT NULL,
  expires_on date,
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

CREATE TABLE contract_template (
  id text PRIMARY KEY,
  code text NOT NULL,
  contract_type_code text,
  title text NOT NULL,
  version_no integer NOT NULL CHECK (version_no >= 1),
  body_text text NOT NULL,
  body_sha256 char(64) NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  UNIQUE (code, version_no),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE contract_template_clause (
  template_id text NOT NULL REFERENCES contract_template (id),
  clause_code text NOT NULL REFERENCES clause_library (code),
  PRIMARY KEY (template_id, clause_code)
);

CREATE TRIGGER finance_instrument_no_delete BEFORE DELETE ON finance_instrument FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER finance_instrument_no_truncate BEFORE TRUNCATE ON finance_instrument FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_obligation_no_delete BEFORE DELETE ON contract_obligation FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_obligation_no_truncate BEFORE TRUNCATE ON contract_obligation FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_collateral_link_no_delete BEFORE DELETE ON contract_collateral_link FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_collateral_link_no_truncate BEFORE TRUNCATE ON contract_collateral_link FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_critical_date_no_delete BEFORE DELETE ON contract_critical_date FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_critical_date_no_truncate BEFORE TRUNCATE ON contract_critical_date FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER license_permit_no_delete BEFORE DELETE ON license_permit FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER license_permit_no_truncate BEFORE TRUNCATE ON license_permit FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER authority_document_no_delete BEFORE DELETE ON authority_document FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER authority_document_no_truncate BEFORE TRUNCATE ON authority_document FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kvkk_verbis_no_delete BEFORE DELETE ON kvkk_verbis FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kvkk_verbis_no_truncate BEFORE TRUNCATE ON kvkk_verbis FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kvkk_processor_agreement_no_delete BEFORE DELETE ON kvkk_processor_agreement FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER kvkk_processor_agreement_no_truncate BEFORE TRUNCATE ON kvkk_processor_agreement FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER legal_dispute_no_delete BEFORE DELETE ON legal_dispute FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER legal_dispute_no_truncate BEFORE TRUNCATE ON legal_dispute FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER intellectual_property_no_delete BEFORE DELETE ON intellectual_property FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER intellectual_property_no_truncate BEFORE TRUNCATE ON intellectual_property FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_template_no_delete BEFORE DELETE ON contract_template FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_template_no_truncate BEFORE TRUNCATE ON contract_template FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_template_clause_no_delete BEFORE DELETE ON contract_template_clause FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER contract_template_clause_no_truncate BEFORE TRUNCATE ON contract_template_clause FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON
  finance_instrument, contract_obligation, contract_collateral_link, contract_critical_date,
  license_permit, authority_document, kvkk_verbis, kvkk_processor_agreement,
  legal_dispute, intellectual_property, contract_template, contract_template_clause
TO mdorm_app;
REVOKE DELETE, TRUNCATE ON
  finance_instrument, contract_obligation, contract_collateral_link, contract_critical_date,
  license_permit, authority_document, kvkk_verbis, kvkk_processor_agreement,
  legal_dispute, intellectual_property, contract_template, contract_template_clause
FROM mdorm_app;
