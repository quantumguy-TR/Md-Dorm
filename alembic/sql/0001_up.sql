-- WP-00 çekirdek. MDM-N-006 hash zinciri, outbox, idempotency.
-- Uzantılar süper kullanıcı adımıyla gelir; burada oluşturulmaz.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
    RAISE EXCEPTION 'pg_trgm yok. deploy/sql/01_extensions.sql çalıştırılmalı';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'unaccent') THEN
    RAISE EXCEPTION 'unaccent yok. deploy/sql/01_extensions.sql çalıştırılmalı';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'btree_gist') THEN
    RAISE EXCEPTION 'btree_gist yok. deploy/sql/01_extensions.sql çalıştırılmalı';
  END IF;
END $$;

CREATE COLLATION IF NOT EXISTS mdorm_tr (provider = icu, locale = 'tr-TR', deterministic = false);
CREATE COLLATION IF NOT EXISTS mdorm_tr_ci (provider = icu, locale = 'tr-TR-u-ks-level2', deterministic = false);

CREATE OR REPLACE FUNCTION mdorm_reject_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'salt ekleme: % kesilemez', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  RAISE EXCEPTION 'salt ekleme: % üzerinde % yasak', TG_TABLE_NAME, TG_OP USING ERRCODE = '42501';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_chain_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  last_seq bigint;
  last_hash text;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext(TG_ARGV[0]));
  EXECUTE format('SELECT seq, row_hash FROM %I ORDER BY seq DESC LIMIT 1', TG_ARGV[0])
    INTO last_seq, last_hash;
  IF last_seq IS NULL THEN
    IF NEW.seq <> 1 OR NEW.prev_hash IS NOT NULL THEN
      RAISE EXCEPTION 'zincir başı bozuk: %', TG_ARGV[0];
    END IF;
  ELSIF NEW.seq <> last_seq + 1 OR NEW.prev_hash IS DISTINCT FROM last_hash THEN
    RAISE EXCEPTION 'zincir kopuk: %', TG_ARGV[0];
  END IF;
  IF NEW.row_hash !~ '^[0-9a-f]{64}$' THEN
    RAISE EXCEPTION 'özet geçersiz: %', TG_ARGV[0];
  END IF;
  RETURN NEW;
END;
$$;

CREATE TABLE audit_log (
  seq bigint PRIMARY KEY,
  at timestamptz NOT NULL,
  actor text NOT NULL,
  actor_position_code text NOT NULL,
  action text NOT NULL,
  object_ref text,
  detail jsonb,
  prev_hash char(64),
  row_hash char(64) NOT NULL
);

CREATE TRIGGER audit_log_chain BEFORE INSERT ON audit_log
  FOR EACH ROW EXECUTE FUNCTION mdorm_chain_guard('audit_log');
CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
  FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

CREATE TABLE decision_trace (
  seq bigint NOT NULL,
  id text NOT NULL,
  decided_at timestamptz NOT NULL,
  decision_key text NOT NULL,
  ruleset_version text NOT NULL,
  caller text NOT NULL,
  caller_position_code text NOT NULL,
  transaction_ref text,
  correlation_id text,
  input jsonb NOT NULL,
  outcome text NOT NULL,
  fired jsonb NOT NULL,
  mode text NOT NULL,
  prev_hash char(64),
  row_hash char(64) NOT NULL,
  PRIMARY KEY (decided_at, id)
) PARTITION BY RANGE (decided_at);

CREATE TABLE decision_trace_2026 PARTITION OF decision_trace FOR VALUES FROM ('2026-01-01+00') TO ('2027-01-01+00');
CREATE TABLE decision_trace_2027 PARTITION OF decision_trace FOR VALUES FROM ('2027-01-01+00') TO ('2028-01-01+00');
CREATE TABLE decision_trace_2028 PARTITION OF decision_trace FOR VALUES FROM ('2028-01-01+00') TO ('2029-01-01+00');
CREATE TABLE decision_trace_2029 PARTITION OF decision_trace FOR VALUES FROM ('2029-01-01+00') TO ('2030-01-01+00');
CREATE TABLE decision_trace_2030 PARTITION OF decision_trace FOR VALUES FROM ('2030-01-01+00') TO ('2031-01-01+00');
CREATE TABLE decision_trace_default PARTITION OF decision_trace DEFAULT;

CREATE INDEX decision_trace_seq ON decision_trace (seq);
CREATE INDEX decision_trace_ref ON decision_trace (transaction_ref);

CREATE TRIGGER decision_trace_chain BEFORE INSERT ON decision_trace
  FOR EACH ROW EXECUTE FUNCTION mdorm_chain_guard('decision_trace');
CREATE TRIGGER decision_trace_no_update BEFORE UPDATE OR DELETE ON decision_trace
  FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER decision_trace_no_truncate BEFORE TRUNCATE ON decision_trace
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

CREATE TABLE outbox_event (
  id text PRIMARY KEY,
  type text NOT NULL,
  subject text,
  payload jsonb NOT NULL,
  correlation_id text,
  schema_version text NOT NULL,
  created_at timestamptz NOT NULL,
  published_at timestamptz
);

CREATE INDEX outbox_unpublished ON outbox_event (created_at) WHERE published_at IS NULL;

CREATE OR REPLACE FUNCTION mdorm_outbox_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'outbox silinemez' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'outbox kesilemez' USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.type IS DISTINCT FROM OLD.type
     OR NEW.subject IS DISTINCT FROM OLD.subject
     OR NEW.payload::text IS DISTINCT FROM OLD.payload::text
     OR NEW.correlation_id IS DISTINCT FROM OLD.correlation_id
     OR NEW.schema_version IS DISTINCT FROM OLD.schema_version
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'outbox olayı değiştirilemez; yalnız published_at yazılır';
  END IF;
  IF OLD.published_at IS NOT NULL AND NEW.published_at IS DISTINCT FROM OLD.published_at THEN
    RAISE EXCEPTION 'outbox yayını geri alınamaz';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER outbox_guard BEFORE UPDATE OR DELETE ON outbox_event
  FOR EACH ROW EXECUTE FUNCTION mdorm_outbox_guard();
CREATE TRIGGER outbox_no_truncate BEFORE TRUNCATE ON outbox_event
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_outbox_guard();

CREATE TABLE idempotency_record (
  actor text NOT NULL,
  idem_key text NOT NULL,
  request_hash char(64) NOT NULL,
  method text NOT NULL,
  path text NOT NULL,
  status_code integer NOT NULL,
  response_json jsonb NOT NULL,
  created_at timestamptz NOT NULL,
  PRIMARY KEY (actor, idem_key)
);

CREATE TRIGGER idempotency_no_update BEFORE UPDATE OR DELETE ON idempotency_record
  FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER idempotency_no_truncate BEFORE TRUNCATE ON idempotency_record
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

CREATE TABLE parameter_definition (
  code text PRIMARY KEY,
  topic text NOT NULL,
  required boolean NOT NULL,
  value jsonb,
  source_note text NOT NULL
);

INSERT INTO parameter_definition (code, topic, required, value, source_note) VALUES
  ('PRM-MDM-02', 'Hareketsiz kaydı pasife alma süresi', true, NULL,
   'Finans Parametre Kataloğu V1.1 bu pakette yok. Değer uydurulmadı.'),
  ('PRM-PAY-04', 'Değişiklik sonrası ilk ödemelerin işaretlenme süresi', true, NULL,
   'Finans Parametre Kataloğu V1.1 bu pakette yok. Değer uydurulmadı.'),
  ('PRM-MDM-04', 'Göçte teyitsiz banka hesabının ödemeye kapanma süresi', true, NULL,
   'Finans Parametre Kataloğu V1.1 bu pakette yok. Değer uydurulmadı.');

CREATE TRIGGER parameter_no_delete BEFORE DELETE ON parameter_definition
  FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER parameter_no_truncate BEFORE TRUNCATE ON parameter_definition
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
