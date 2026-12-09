DO $$
BEGIN
  IF current_setting('mdorm.allow_destructive_downgrade', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION '0001 geri alma çekirdek tabloları düşürür. Yıkıcı geri alma kapalı.';
  END IF;
END $$;
DROP TABLE IF EXISTS parameter_definition;
DROP TABLE IF EXISTS idempotency_record;
DROP TABLE IF EXISTS outbox_event;
DROP TABLE IF EXISTS decision_trace;
DROP TABLE IF EXISTS audit_log;
DROP FUNCTION IF EXISTS mdorm_outbox_guard();
DROP FUNCTION IF EXISTS mdorm_chain_guard();
DROP FUNCTION IF EXISTS mdorm_reject_mutation();
DROP COLLATION IF EXISTS mdorm_tr_ci;
DROP COLLATION IF EXISTS mdorm_tr;
