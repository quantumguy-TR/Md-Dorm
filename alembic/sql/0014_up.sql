-- Üretim, insan kaynakları, ortak hizmet ve raporlama hiyerarşisi. Silme yok.
-- Bordro tutarı yoktur. Maaş saklanmaz.

CREATE TABLE bom_header (
  id text PRIMARY KEY,
  product_code text NOT NULL,
  version_no integer NOT NULL CHECK (version_no >= 1),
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
  UNIQUE (product_code, version_no),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE bom_line (
  id text PRIMARY KEY,
  header_id text NOT NULL REFERENCES bom_header (id),
  component_code text NOT NULL,
  quantity numeric(18, 4) NOT NULL CHECK (quantity > 0),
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

CREATE TABLE routing_header (
  id text PRIMARY KEY,
  code text NOT NULL,
  version_no integer NOT NULL CHECK (version_no >= 1),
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
  UNIQUE (code, version_no),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE routing_operation (
  id text PRIMARY KEY,
  header_id text NOT NULL REFERENCES routing_header (id),
  seq integer NOT NULL CHECK (seq >= 1),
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
  UNIQUE (header_id, seq),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE product_lifecycle (
  id text PRIMARY KEY,
  product_code text NOT NULL UNIQUE,
  life_state text NOT NULL DEFAULT 'TASLAK' CHECK (life_state IN ('TASLAK', 'AKTIF', 'DURDURULDU', 'ARSIV')),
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

CREATE TABLE fixed_asset (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  location_id text REFERENCES location (id),
  org_unit_id text REFERENCES org_unit (id),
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

CREATE TABLE hr_position (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  org_unit_id text REFERENCES org_unit (id),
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

CREATE TABLE hr_employee (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  position_id text REFERENCES hr_position (id),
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

CREATE TABLE training_catalog (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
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

CREATE TABLE training_record (
  id text PRIMARY KEY,
  employee_id text NOT NULL REFERENCES hr_employee (id),
  catalog_id text NOT NULL REFERENCES training_catalog (id),
  completed_on date,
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

CREATE TABLE rotation_record (
  id text PRIMARY KEY,
  employee_id text NOT NULL REFERENCES hr_employee (id),
  from_position_id text REFERENCES hr_position (id),
  to_position_id text NOT NULL REFERENCES hr_position (id),
  rotated_on date NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (from_position_id IS NULL OR from_position_id <> to_position_id),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE payroll_reference (
  id text PRIMARY KEY,
  employee_id text NOT NULL REFERENCES hr_employee (id),
  period_code text NOT NULL,
  reference_code text NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAYLI')),
  version integer NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  UNIQUE (employee_id, period_code),
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE TABLE shared_service (
  id text PRIMARY KEY,
  kind text NOT NULL CHECK (kind IN ('ISG', 'CEVRE', 'TEKNOLOJI', 'TEMIZLIK')),
  title text NOT NULL,
  org_unit_id text REFERENCES org_unit (id),
  location_id text REFERENCES location (id),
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

CREATE TABLE reporting_node (
  id text PRIMARY KEY,
  org_unit_id text REFERENCES org_unit (id),
  parent_id text REFERENCES reporting_node (id),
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

CREATE TRIGGER bom_header_no_delete BEFORE DELETE ON bom_header FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bom_header_no_truncate BEFORE TRUNCATE ON bom_header FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bom_line_no_delete BEFORE DELETE ON bom_line FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bom_line_no_truncate BEFORE TRUNCATE ON bom_line FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER routing_header_no_delete BEFORE DELETE ON routing_header FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER routing_header_no_truncate BEFORE TRUNCATE ON routing_header FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER routing_operation_no_delete BEFORE DELETE ON routing_operation FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER routing_operation_no_truncate BEFORE TRUNCATE ON routing_operation FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER product_lifecycle_no_delete BEFORE DELETE ON product_lifecycle FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER product_lifecycle_no_truncate BEFORE TRUNCATE ON product_lifecycle FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER fixed_asset_no_delete BEFORE DELETE ON fixed_asset FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER fixed_asset_no_truncate BEFORE TRUNCATE ON fixed_asset FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hr_position_no_delete BEFORE DELETE ON hr_position FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hr_position_no_truncate BEFORE TRUNCATE ON hr_position FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hr_employee_no_delete BEFORE DELETE ON hr_employee FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER hr_employee_no_truncate BEFORE TRUNCATE ON hr_employee FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER training_catalog_no_delete BEFORE DELETE ON training_catalog FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER training_catalog_no_truncate BEFORE TRUNCATE ON training_catalog FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER training_record_no_delete BEFORE DELETE ON training_record FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER training_record_no_truncate BEFORE TRUNCATE ON training_record FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rotation_record_no_delete BEFORE DELETE ON rotation_record FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rotation_record_no_truncate BEFORE TRUNCATE ON rotation_record FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER payroll_reference_no_delete BEFORE DELETE ON payroll_reference FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER payroll_reference_no_truncate BEFORE TRUNCATE ON payroll_reference FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER shared_service_no_delete BEFORE DELETE ON shared_service FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER shared_service_no_truncate BEFORE TRUNCATE ON shared_service FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER reporting_node_no_delete BEFORE DELETE ON reporting_node FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER reporting_node_no_truncate BEFORE TRUNCATE ON reporting_node FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON
  bom_header, bom_line, routing_header, routing_operation, product_lifecycle, fixed_asset,
  hr_position, hr_employee, training_catalog, training_record, rotation_record, payroll_reference,
  shared_service, reporting_node
TO mdorm_app;
REVOKE DELETE, TRUNCATE ON
  bom_header, bom_line, routing_header, routing_operation, product_lifecycle, fixed_asset,
  hr_position, hr_employee, training_catalog, training_record, rotation_record, payroll_reference,
  shared_service, reporting_node
FROM mdorm_app;
