DO $$
BEGIN
  IF current_setting('mdorm.allow_destructive_downgrade', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION '0002 geri alma altın kayıt tablosunu düşürür. Yıkıcı geri alma kapalı.';
  END IF;
END $$;
DROP TABLE IF EXISTS ref_logo_firm;
DROP TABLE IF EXISTS ref_sector;
DROP TABLE IF EXISTS ruleset_release;
DROP TABLE IF EXISTS rule_simulation;
DROP TABLE IF EXISTS rule_test_case;
DROP TABLE IF EXISTS rule_version;
DROP TABLE IF EXISTS rule_definition;
DROP TABLE IF EXISTS approval_task;
DROP TABLE IF EXISTS change_request;
DROP TABLE IF EXISTS entity_version;
DROP TABLE IF EXISTS bank_account;
DROP TABLE IF EXISTS party_company_link;
DROP TABLE IF EXISTS party_role;
DROP TABLE IF EXISTS party_identifier;
DROP TABLE IF EXISTS party;
DROP FUNCTION IF EXISTS mdorm_business_delete_guard();
