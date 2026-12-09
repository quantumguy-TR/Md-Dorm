-- Zincir sırası, saklama onayı ve yıkıcı geri alma kilidi.

ALTER TABLE access_audit ADD COLUMN IF NOT EXISTS seq bigint;
ALTER TABLE destruction_certificate ADD COLUMN IF NOT EXISTS seq bigint;

-- Sıra doldurma yalnız seq yazar. row_hash ve prev_hash aynı kalır.
-- Salt ekleme tetiği bu pencerede kapalıdır ve göç bitmeden yeniden açılır.
ALTER TABLE access_audit DISABLE TRIGGER access_audit_no_update;
ALTER TABLE destruction_certificate DISABLE TRIGGER certificate_no_update;

WITH ordered AS (
  SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM access_audit WHERE seq IS NULL
)
UPDATE access_audit AS a SET seq = ordered.n FROM ordered WHERE a.id = ordered.id AND a.seq IS NULL;

WITH ordered AS (
  SELECT id, row_number() OVER (ORDER BY created_at, id) AS n FROM destruction_certificate WHERE seq IS NULL
)
UPDATE destruction_certificate AS a SET seq = ordered.n FROM ordered WHERE a.id = ordered.id AND a.seq IS NULL;

ALTER TABLE access_audit ENABLE TRIGGER access_audit_no_update;
ALTER TABLE destruction_certificate ENABLE TRIGGER certificate_no_update;

ALTER TABLE access_audit ALTER COLUMN seq SET NOT NULL;
ALTER TABLE destruction_certificate ALTER COLUMN seq SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS access_audit_seq ON access_audit (seq);
CREATE UNIQUE INDEX IF NOT EXISTS destruction_certificate_seq ON destruction_certificate (seq);

DROP TRIGGER IF EXISTS access_audit_chain ON access_audit;
CREATE TRIGGER access_audit_chain BEFORE INSERT ON access_audit
  FOR EACH ROW EXECUTE FUNCTION mdorm_chain_guard('access_audit');
DROP TRIGGER IF EXISTS destruction_certificate_chain ON destruction_certificate;
CREATE TRIGGER destruction_certificate_chain BEFORE INSERT ON destruction_certificate
  FOR EACH ROW EXECUTE FUNCTION mdorm_chain_guard('destruction_certificate');

ALTER TABLE retention_rule ADD COLUMN IF NOT EXISTS proposed_days integer;
ALTER TABLE retention_rule ADD COLUMN IF NOT EXISTS proposed_by text;
ALTER TABLE retention_rule ADD COLUMN IF NOT EXISTS approved_by text;
ALTER TABLE retention_rule ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'TASLAK';

ALTER TABLE dsar_request ADD COLUMN IF NOT EXISTS closed_by text;
ALTER TABLE example_parameter ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'TASLAK';
ALTER TABLE example_parameter ADD COLUMN IF NOT EXISTS approved_by text;

CREATE OR REPLACE FUNCTION mdorm_reject_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on'
       OR current_setting('application_name', true) IS DISTINCT FROM 'mdorm-maintenance' THEN
      RAISE EXCEPTION 'salt ekleme: % kesilemez', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  RAISE EXCEPTION 'salt ekleme: % üzerinde % yasak', TG_TABLE_NAME, TG_OP USING ERRCODE = '42501';
END;
$$;
