-- Uygulama rolü. DELETE yoktur. Zincir tablolarında UPDATE yoktur.
-- Tek sunucu deyimi. Yanlış hedefte hiçbir CONNECT, şema, tablo veya varsayılan ACL yazılmaz.
-- psql bu satırdan sonra hatada durur; çağıran ON_ERROR_STOP kapalı olsa da.
\set ON_ERROR_STOP on
SELECT set_config('mdorm.grant_database', :'mdorm_grant_database', false);
\if :{?mdorm_grant_mode}
SELECT set_config('mdorm.grant_mode', :'mdorm_grant_mode', false);
\else
SELECT set_config('mdorm.grant_mode', '', false);
\endif
DO $mdorm_app_grant$
DECLARE
  expected text := current_setting('mdorm.grant_database', true);
  grant_mode text := current_setting('mdorm.grant_mode', true);
  rel regclass;
BEGIN
  IF expected IS NULL OR btrim(expected) = '' THEN
    RAISE EXCEPTION 'Açık kopya hedefi yok. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
  END IF;
  IF position('?' in expected) > 0 OR position('#' in expected) > 0 OR position(' ' in expected) > 0 OR position(';' in expected) > 0 THEN
    RAISE EXCEPTION 'Kopya adı sorgu veya ayrım içeremez. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
  END IF;
  IF expected <> current_database() THEN
    RAISE EXCEPTION 'Oturum seçilen kopyada değil. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
  END IF;
  IF grant_mode = 'ilk' THEN
    IF expected <> 'mdorm_dev' THEN
      RAISE EXCEPTION 'İlk kurulum yalnız mdorm_dev. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
    END IF;
  ELSIF grant_mode = 'yerinde' THEN
    IF expected <> 'mdorm_dev' THEN
      RAISE EXCEPTION 'Yerinde yükseltme yalnız mdorm_dev. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
    END IF;
  ELSIF grant_mode = 'geri' THEN
    IF expected !~ '^mdorm_swap_[0-9a-f]{6}$' THEN
      RAISE EXCEPTION 'Geri alma yalnız takas adıdır. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
    END IF;
  ELSIF grant_mode IS NULL OR btrim(grant_mode) = '' OR grant_mode = 'klon' THEN
    IF expected !~ '^mdorm_restore_[a-z0-9_]{1,24}$' OR position('mdorm_dev' in expected) > 0 THEN
      RAISE EXCEPTION 'Kopya adı tam tanımlı değil. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
    END IF;
  ELSE
    RAISE EXCEPTION 'Grant kipi yok. Hiçbir yetki yazılmadı.' USING ERRCODE = '42501';
  END IF;
  -- MDORM_GRANT_BODY_BEGIN
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO mdorm_app', current_database());
  GRANT USAGE ON SCHEMA public TO mdorm_app;
  GRANT SELECT, INSERT, UPDATE ON
    party,
    party_identifier,
    party_role,
    party_company_link,
    bank_account,
    change_request,
    approval_task,
    rule_definition,
    rule_test_case,
    outbox_event
  TO mdorm_app;
  GRANT SELECT, INSERT ON
    audit_log,
    decision_trace,
    entity_version,
    rule_version,
    rule_simulation,
    ruleset_release,
    rule_effect,
    idempotency_record
  TO mdorm_app;
  GRANT SELECT ON parameter_definition, ref_sector, ref_logo_firm TO mdorm_app;
  FOR rel IN
    SELECT inhrelid FROM pg_inherits WHERE inhparent = 'decision_trace'::regclass
  LOOP
    EXECUTE format('GRANT SELECT, INSERT ON %s TO mdorm_app', rel);
    EXECUTE format('REVOKE UPDATE, DELETE, TRUNCATE ON %s FROM mdorm_app', rel);
  END LOOP;
  REVOKE DELETE, TRUNCATE ON ALL TABLES IN SCHEMA public FROM mdorm_app;
  REVOKE UPDATE ON
    audit_log,
    decision_trace,
    entity_version,
    rule_version,
    rule_simulation,
    ruleset_release,
    rule_effect,
    idempotency_record,
    parameter_definition,
    ref_sector,
    ref_logo_firm
  FROM mdorm_app;
  -- 0004-0010. Baştaki kopyada göç no-op olsa da aynı liste yeniden uygulanır. DELETE yoktur.
  GRANT SELECT, INSERT, UPDATE ON
    product, packaging, sku, org_unit, location, contract_card, contract_clause,
    merge_record, configurable_value, category, logo_org_map, customer_pack_spec
  TO mdorm_app;
  GRANT SELECT, INSERT ON consumer_inbox, dead_letter TO mdorm_app;
  GRANT SELECT, INSERT, UPDATE ON
    product_category, product_hazard, org_succession, field_card, retention_rule,
    legal_hold, quality_issue, external_fixture, approval_chain_table, approval_chain_row
  TO mdorm_app;
  GRANT SELECT, INSERT ON destruction_certificate, access_audit, quality_score_record TO mdorm_app;
  GRANT SELECT, INSERT, UPDATE ON gtin_prefix, gtin_assignment, dsar_request, logo_field_map, logo_fixture TO mdorm_app;
  GRANT SELECT, INSERT ON example_parameter TO mdorm_app;
  GRANT SELECT, INSERT, UPDATE ON
    representation_authority, representation_member, representation_cancel,
    material_source_code, contract_material_line, verification_observation, integration_message,
    contract_type, clause_library, contract_type_clause
  TO mdorm_app;
  -- 0011. Tablo yetkisi durur; sütun ayrıca ve idempotent yazılır.
  GRANT UPDATE (unlimited) ON representation_authority TO mdorm_app;
  GRANT SELECT, INSERT ON signature_snapshot TO mdorm_app;
  GRANT SELECT, INSERT ON
    contract_blob, contract_document, clause_extract, field_proposal, field_decision
  TO mdorm_app;
  GRANT SELECT ON clm_field_map TO mdorm_app;
  REVOKE UPDATE ON
    consumer_inbox, dead_letter,
    destruction_certificate, access_audit, quality_score_record,
    example_parameter, signature_snapshot,
    contract_blob, contract_document, clause_extract, field_proposal, field_decision, clm_field_map
  FROM mdorm_app;
  REVOKE DELETE, TRUNCATE ON ALL TABLES IN SCHEMA public FROM mdorm_app;
  GRANT UPDATE (text_layer, page_count, ocr_status) ON contract_document TO mdorm_app;
  -- 0012. Sözleşme hukuku ve finansal enstrüman. DELETE yoktur.
  GRANT SELECT, INSERT, UPDATE ON
    finance_instrument, contract_obligation, contract_collateral_link, contract_critical_date,
    license_permit, authority_document, kvkk_verbis, kvkk_processor_agreement,
    legal_dispute, intellectual_property, contract_template, contract_template_clause
  TO mdorm_app;
  -- 0013. Banka, maliyet, marka, lojistik, gümrük, kalite. DELETE yoktur.
  GRANT SELECT, INSERT, UPDATE ON
    bank_master, collection_channel, cash_position, cost_snapshot, price_node, brand, brand_link,
    logistics_service, customs_file, quality_standard
  TO mdorm_app;
  -- 0020. Kullanıcı kapsamı. DELETE yoktur. Kaldırma pasifleştirmedir.
  GRANT SELECT, INSERT, UPDATE ON app_user_scope TO mdorm_app;
  -- 0018. Kullanıcı, oturum ve giriş denetimi. DELETE yoktur.
  GRANT SELECT, INSERT, UPDATE ON app_user, app_session, login_audit TO mdorm_app;
  -- 0017. Yeni tablo yok. product, packaging, sku, org_unit ve customer_pack_spec sütunları bu GRANT ile gelir. DELETE yoktur.
  -- 0016. Yeni tablo yok. product_lifecycle geçiş sütunları bu GRANT ile gelir. DELETE yoktur.
  -- 0015. Yeni tablo yok. location, party_role ve contract_card sütunları bu GRANT ile gelir. DELETE yoktur.
  -- 0022-0026. Olmayan tablo atlanır. Var olan her tabloya yetki yazılır.
  IF to_regclass('public.apivom_evidence') IS NOT NULL THEN
    GRANT SELECT, INSERT ON apivom_evidence TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_gazette') IS NOT NULL THEN
    GRANT SELECT, INSERT ON apivom_gazette TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_nace') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_nace TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_address') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_address TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_capital') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_capital TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_branch') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_branch TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_bankruptcy') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_bankruptcy TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_representation_proposal') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_representation_proposal TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_budget_day') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_budget_day TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_budget_hold') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON apivom_budget_hold TO mdorm_app;
  END IF;
  IF to_regclass('public.apivom_evidence') IS NOT NULL THEN
    REVOKE UPDATE, DELETE, TRUNCATE ON apivom_evidence FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_gazette') IS NOT NULL THEN
    REVOKE UPDATE, DELETE, TRUNCATE ON apivom_gazette FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_nace') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_nace FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_address') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_address FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_capital') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_capital FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_branch') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_branch FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_bankruptcy') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_bankruptcy FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_representation_proposal') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_representation_proposal FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_budget_day') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_budget_day FROM mdorm_app;
  END IF;
  IF to_regclass('public.apivom_budget_hold') IS NOT NULL THEN
    REVOKE DELETE, TRUNCATE ON apivom_budget_hold FROM mdorm_app;
  END IF;
  -- 0014. Üretim, insan kaynakları, ortak hizmet, raporlama. DELETE yoktur.
  GRANT SELECT, INSERT, UPDATE ON
    bom_header, bom_line, routing_header, routing_operation, product_lifecycle, fixed_asset,
    hr_position, hr_employee, training_catalog, training_record, rotation_record, payroll_reference,
    shared_service, reporting_node
  TO mdorm_app;
  -- MDORM_GRANT_BODY_END
END
$mdorm_app_grant$;
