-- Sentetik DEV dilimi: altın kayıt, onay, kural, referans.

CREATE TABLE party (
  id text PRIMARY KEY,
  code text NOT NULL UNIQUE,
  party_type text NOT NULL CHECK (party_type IN ('TUZEL', 'GERCEK')),
  title_raw text NOT NULL,
  title_norm text NOT NULL,
  country char(2) NOT NULL,
  grup_ici boolean,
  grup_ici_note text NOT NULL,
  status text NOT NULL CHECK (status IN ('TASLAK', 'ONAY_BEKLIYOR', 'AKTIF', 'BLOKE', 'PASIF', 'ARSIV')),
  version integer NOT NULL,
  data_class text NOT NULL CHECK (data_class IN ('ACIK', 'IC', 'GIZLI', 'KISISEL')),
  scope_firma text[] NOT NULL,
  scope_sektor text[] NOT NULL,
  scope_note text NOT NULL DEFAULT '',
  source text NOT NULL CHECK (source IN ('KULLANICI', 'API', 'DIS_KAYNAK', 'GOC', 'NEXUS_ONERI')),
  valid_from date NOT NULL,
  valid_to date,
  recorded_at timestamptz NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE INDEX party_title_trgm ON party USING gin (title_norm gin_trgm_ops);
CREATE INDEX party_status ON party (status);

CREATE TABLE party_identifier (
  party_id text NOT NULL REFERENCES party (id),
  id_type text NOT NULL CHECK (id_type IN ('VKN', 'TCKN', 'MERSIS', 'YABANCI_VERGI')),
  id_value text NOT NULL,
  country char(2) NOT NULL,
  active boolean NOT NULL DEFAULT true,
  PRIMARY KEY (party_id, id_type, country)
);

CREATE UNIQUE INDEX uq_party_identifier_active
  ON party_identifier (id_type, country, id_value) WHERE active;

CREATE TABLE party_role (
  party_id text NOT NULL REFERENCES party (id),
  role_type text NOT NULL CHECK (role_type IN ('MUSTERI', 'TEDARIKCI', 'LOJISTIK', 'BANKA', 'KAMU')),
  attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
  PRIMARY KEY (party_id, role_type)
);

CREATE TABLE party_company_link (
  party_id text NOT NULL REFERENCES party (id),
  firma_no text NOT NULL,
  sektor char(2) NOT NULL,
  logo_clcard_code text,
  logo_logicalref bigint,
  status text NOT NULL CHECK (status IN ('AKTIF', 'BLOKE', 'PASIF')),
  PRIMARY KEY (party_id, firma_no, sektor)
);

CREATE TABLE bank_account (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  iban text NOT NULL,
  currency char(3) NOT NULL,
  status text NOT NULL CHECK (status IN ('TEYIT_BEKLIYOR', 'AKTIF', 'BLOKE', 'PASIF')),
  verified_channel text,
  verified_by_subject text,
  verified_by_position text,
  verified_at timestamptz,
  request_channel text NOT NULL,
  CHECK (
    status <> 'AKTIF'
    OR (
      verified_channel IS NOT NULL
      AND verified_at IS NOT NULL
      AND verified_by_position IS NOT NULL
      AND verified_by_subject IS NOT NULL
    )
  )
);

CREATE TABLE entity_version (
  entity_type text NOT NULL,
  entity_id text NOT NULL,
  version integer NOT NULL,
  snapshot jsonb NOT NULL,
  diff jsonb,
  reason text NOT NULL,
  changed_by text NOT NULL,
  changed_by_position text NOT NULL,
  approved_by text,
  approved_by_position text,
  source text NOT NULL,
  valid_from date NOT NULL,
  recorded_at timestamptz NOT NULL,
  PRIMARY KEY (entity_type, entity_id, version)
);

CREATE TABLE change_request (
  id text PRIMARY KEY,
  entity_type text NOT NULL,
  entity_id text,
  change_type smallint NOT NULL CHECK (change_type IN (1, 2, 3)),
  critical boolean NOT NULL DEFAULT false,
  payload jsonb NOT NULL,
  channel text NOT NULL,
  requested_by text NOT NULL,
  requested_by_position text NOT NULL,
  last_modified_by text NOT NULL,
  status text NOT NULL,
  kkdm_package_id text,
  source text NOT NULL,
  rejection_reason text,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL
);

CREATE TABLE approval_task (
  id text PRIMARY KEY,
  subject_type text NOT NULL,
  subject_id text NOT NULL,
  required_role text NOT NULL,
  status text NOT NULL,
  decided_by text,
  decided_by_position text,
  decision text,
  reason text,
  created_at timestamptz NOT NULL,
  decided_at timestamptz
);

CREATE TABLE rule_definition (
  rule_id text PRIMARY KEY,
  version integer NOT NULL,
  family text NOT NULL,
  title text NOT NULL,
  decision_key text NOT NULL,
  event text NOT NULL,
  owner_position_code text NOT NULL,
  source jsonb NOT NULL,
  scope jsonb NOT NULL,
  layer text NOT NULL,
  inputs jsonb NOT NULL,
  graph jsonb NOT NULL,
  graph_sha256 char(64) NOT NULL,
  declared_outcome text NOT NULL,
  mode text NOT NULL,
  fail_policy text,
  valid_from date NOT NULL,
  valid_to date,
  status text NOT NULL,
  visibility text NOT NULL,
  author_subject text NOT NULL,
  author_position_code text NOT NULL,
  sentence text NOT NULL,
  kkdm_package_id text,
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL
);

CREATE TABLE rule_version (
  rule_id text NOT NULL,
  version integer NOT NULL,
  definition jsonb NOT NULL,
  graph_sha256 char(64) NOT NULL,
  mode text NOT NULL,
  fail_policy text NOT NULL,
  status text NOT NULL,
  valid_from date NOT NULL,
  valid_to date,
  author_subject text NOT NULL,
  author_position_code text NOT NULL,
  approver_subject text NOT NULL,
  approver_position_code text NOT NULL,
  simulation_ref text,
  simulation_kind text NOT NULL,
  published_at timestamptz NOT NULL,
  PRIMARY KEY (rule_id, version)
);

CREATE TABLE rule_test_case (
  id text PRIMARY KEY,
  rule_id text NOT NULL REFERENCES rule_definition (rule_id),
  version integer NOT NULL,
  name text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('GECEN', 'TAKILAN', 'SINIR')),
  facts jsonb NOT NULL,
  expect_outcome text NOT NULL,
  last_passed boolean,
  last_detail jsonb,
  UNIQUE (rule_id, version, kind)
);

CREATE TABLE rule_simulation (
  id text PRIMARY KEY,
  rule_id text NOT NULL,
  version integer NOT NULL,
  kind text NOT NULL,
  summary jsonb NOT NULL,
  created_by text NOT NULL,
  created_by_position text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE ruleset_release (
  label text PRIMARY KEY,
  released_at timestamptz NOT NULL,
  entries jsonb NOT NULL
);

CREATE TABLE ref_sector (
  code char(2) PRIMARY KEY,
  name text NOT NULL,
  logo_firm_note text NOT NULL,
  nexus_vertical text,
  confirmation text NOT NULL
);

CREATE TABLE ref_logo_firm (
  firma_no text PRIMARY KEY,
  title text,
  tax_office text,
  note text NOT NULL,
  confirmation text NOT NULL,
  activity text NOT NULL
);

INSERT INTO ref_sector (code, name, logo_firm_note, nexus_vertical, confirmation) VALUES
  ('01', 'Akaryakıt', '701 / 705', 'akaryakit', 'TASARIM_PAKETI'),
  ('02', 'Otomotiv', '707', 'otomotiv', 'TASARIM_PAKETI'),
  ('03', 'Araç Muayene', '702', 'arac_muayene', 'TASARIM_PAKETI'),
  ('04', 'Tuz', '702 / 744', 'kimya', 'TASARIM_PAKETI'),
  ('05', 'Sıvı Tuz', '702', 'kimya', 'TASARIM_PAKETI'),
  ('06', '', '', NULL, 'BOS'),
  ('07', 'Lojistik', '702 (muhtemel)', 'grup', 'TEYIT_BEKLIYOR'),
  ('08', '', '', NULL, 'BOS'),
  ('09', 'Araç Kiralama', 'teyit', 'otomotiv / grup', 'TEYIT_BEKLIYOR'),
  ('10', 'Mermer', '702', 'mermer', 'TASARIM_PAKETI'),
  ('11', 'GES', '702 / 719', 'enerji', 'TASARIM_PAKETI'),
  ('12', '', '', NULL, 'BOS'),
  ('13', 'Sera', '702', 'tarim', 'TASARIM_PAKETI'),
  ('14', 'Klor Alkali', '702', 'kimya', 'TASARIM_PAKETI'),
  ('15', '', '', NULL, 'BOS'),
  ('16', 'Sodyum Sülfat', '702', 'kimya', 'TASARIM_PAKETI'),
  ('17', '', '', NULL, 'BOS'),
  ('18', 'Tarım', '719', 'tarim', 'TASARIM_PAKETI'),
  ('90', 'Merkez', 'tüm firmalar', 'grup', 'TASARIM_PAKETI');

INSERT INTO ref_logo_firm (firma_no, title, tax_office, note, confirmation, activity) VALUES
  ('701', 'Koyuncu Akaryakıt Otom. Tic. San. A.Ş.', 'Meram', 'Akaryakıt (01)', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('702', 'Koyuncu Nakliye Pazarlama ve Tic. A.Ş.', 'Meram', 'Tek firmada 9 iş kolu; ISO/IEC 27001 belgeli', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('705', 'İbrahim Koyuncu', 'Kadınhanı', 'Şahıs; akaryakıt', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('707', 'Koyuncu Motorlu Araçlar A.Ş.', 'Selçuk', 'Otomotiv (02)', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('718', 'Nox Madencilik Yatırım A.Ş.', 'Selçuk', '', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('719', 'KYNC Teknoloji Enerji A.Ş.', 'Meram', 'GES (11), Tarım (18)', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('734', 'Gasterm Madencilik San. ve Tic. A.Ş.', 'Meram', '', 'TEYIT_EDILMEDI_A11', 'AKTIF'),
  ('703', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('704', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('711', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('716', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('717', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('737', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('738', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('742', NULL, NULL, 'Pasif. Unvan bu pakette yok.', 'TEYIT_EDILMEDI_A11', 'PASIF'),
  ('744', NULL, NULL, 'Pasif. Unvan bu pakette yok. Sektör 04 notunda geçer.', 'TEYIT_EDILMEDI_A11', 'PASIF');

CREATE OR REPLACE FUNCTION mdorm_business_delete_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
END;
$$;

CREATE TRIGGER party_no_delete BEFORE DELETE ON party FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER party_no_truncate BEFORE TRUNCATE ON party FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER party_identifier_no_delete BEFORE DELETE ON party_identifier FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER party_identifier_no_truncate BEFORE TRUNCATE ON party_identifier FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER party_role_no_delete BEFORE DELETE ON party_role FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER party_role_no_truncate BEFORE TRUNCATE ON party_role FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER link_no_delete BEFORE DELETE ON party_company_link FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER link_no_truncate BEFORE TRUNCATE ON party_company_link FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bank_no_delete BEFORE DELETE ON bank_account FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER bank_no_truncate BEFORE TRUNCATE ON bank_account FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER version_no_update BEFORE UPDATE OR DELETE ON entity_version FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER version_no_truncate BEFORE TRUNCATE ON entity_version FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER cr_no_delete BEFORE DELETE ON change_request FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER cr_no_truncate BEFORE TRUNCATE ON change_request FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER task_no_delete BEFORE DELETE ON approval_task FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER task_no_truncate BEFORE TRUNCATE ON approval_task FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rule_no_delete BEFORE DELETE ON rule_definition FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rule_no_truncate BEFORE TRUNCATE ON rule_definition FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rule_version_no_update BEFORE UPDATE OR DELETE ON rule_version FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER rule_version_no_truncate BEFORE TRUNCATE ON rule_version FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER rule_test_no_delete BEFORE DELETE ON rule_test_case FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER rule_test_no_truncate BEFORE TRUNCATE ON rule_test_case FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER sim_no_delete BEFORE DELETE ON rule_simulation FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER sim_no_truncate BEFORE TRUNCATE ON rule_simulation FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER ruleset_no_update BEFORE UPDATE OR DELETE ON ruleset_release FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER ruleset_no_truncate BEFORE TRUNCATE ON ruleset_release FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER sector_no_delete BEFORE DELETE ON ref_sector FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER sector_no_truncate BEFORE TRUNCATE ON ref_sector FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER firm_no_delete BEFORE DELETE ON ref_logo_firm FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER firm_no_truncate BEFORE TRUNCATE ON ref_logo_firm FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
