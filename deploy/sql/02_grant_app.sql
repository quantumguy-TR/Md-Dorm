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
  -- Örnek parametre onayı yalnız durum ve onaylayanı yazar; değer, not ve yazan değişmez.
  GRANT UPDATE (status, approved_by) ON example_parameter TO mdorm_app;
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
  GRANT SELECT ON app_user TO mdorm_app;
  GRANT SELECT, INSERT, UPDATE ON app_session, login_audit TO mdorm_app;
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
  -- 0073. Sicil kaydı yalnız eklenir.
  IF to_regclass('public.party_sicil') IS NOT NULL THEN
    GRANT SELECT, INSERT ON party_sicil, party_sicil_kisi TO mdorm_app;
    REVOKE UPDATE ON party_sicil, party_sicil_kisi FROM mdorm_app;
    GRANT SELECT, INSERT, UPDATE ON sicil_butce_gun TO mdorm_app;
  END IF;
  -- 0079. Şerh ve şube satırları yalnız eklenir.
  IF to_regclass('public.party_sicil_serh') IS NOT NULL THEN
    GRANT SELECT, INSERT ON party_sicil_serh, party_sicil_sube, party_kimlik_dogrulama TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON party_sicil_serh, party_sicil_sube, party_kimlik_dogrulama FROM mdorm_app;
  END IF;
  -- 0081. Kişi-kurum bağı ve durum olayları yalnız eklenir.
  IF to_regclass('public.kisi_kurum_bag') IS NOT NULL THEN
    GRANT SELECT, INSERT ON kisi_kurum_bag, kisi_kurum_bag_olay TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON kisi_kurum_bag, kisi_kurum_bag_olay FROM mdorm_app;
  END IF;
  -- 0082. Maliyet tasarımı kataloğu yalnız eklenir; yeni hâl yeni sürümdür.
  IF to_regclass('public.maliyet_tasarim') IS NOT NULL THEN
    GRANT SELECT, INSERT ON maliyet_tasarim TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON maliyet_tasarim FROM mdorm_app;
  END IF;
  -- 0083. Ürün teknik bilgisi yalnız eklenir; yeni hâl yeni sürümdür.
  IF to_regclass('public.urun_teknik') IS NOT NULL THEN
    GRANT SELECT, INSERT ON urun_teknik TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON urun_teknik FROM mdorm_app;
  END IF;
  -- 0075. Risk satırları yalnız eklenir.
  IF to_regclass('public.party_risk') IS NOT NULL THEN
    GRANT SELECT, INSERT ON party_risk TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON party_risk FROM mdorm_app;
  END IF;
  -- 0085. Altın kayıt işareti satırları yalnız eklenir.
  IF to_regclass('public.party_altin_isaret') IS NOT NULL THEN
    GRANT SELECT, INSERT ON party_altin_isaret TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON party_altin_isaret FROM mdorm_app;
  END IF;
  -- 0077. Eşleme eşikleri yalnız göçle eklenir; uygulama okur.
  IF to_regclass('public.esleme_esik') IS NOT NULL THEN
    GRANT SELECT ON esleme_esik TO mdorm_app;
    REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON esleme_esik FROM mdorm_app;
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
  -- 0033. Altın aday kuyruğu. Karar satırı yalnız eklenir. DELETE yoktur.
  IF to_regclass('public.altin_aday') IS NOT NULL THEN
    GRANT SELECT, INSERT ON altin_aday TO mdorm_app;
    GRANT SELECT ON altin_sozlesme TO mdorm_app;
    GRANT SELECT ON altin_aday_karar TO mdorm_app;
    REVOKE UPDATE, DELETE, TRUNCATE ON altin_aday FROM mdorm_app;
    REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON altin_aday_karar FROM mdorm_app;
    REVOKE DELETE, TRUNCATE ON altin_sozlesme FROM mdorm_app;
  END IF;
  IF to_regclass('public.oznitelik_karar_kaydi') IS NOT NULL THEN
    GRANT SELECT ON oznitelik_karar_kaydi TO mdorm_app;
    REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON oznitelik_karar_kaydi FROM mdorm_app;
  END IF;
  IF to_regclass('public.alan_karti') IS NOT NULL THEN
    GRANT SELECT ON alan_karti, kural_ailesi, olay_katalogu, kci_kimlik, katalog_bosluk TO mdorm_app;
    GRANT SELECT, INSERT, UPDATE ON oznitelik_tanimi TO mdorm_app;
    GRANT SELECT, INSERT ON oznitelik_deger TO mdorm_app;
    REVOKE UPDATE ON oznitelik_deger FROM mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_istek_ac(text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_istek_ac(text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_bilet_uygun(text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_bilet_uygun(text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_altin_oneri(text,text,text,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_altin_oneri(text, text, text, timestamptz) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_altin_onay(text,timestamptz,text,text,text,text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_altin_onay(text,timestamptz,text,text,text,text,text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_oznitelik_karar_ekle(text,text,text,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_oznitelik_karar_ekle(text, text, text, timestamptz) TO mdorm_app;
  END IF;
  IF to_regclass('public.altin_yasam') IS NOT NULL THEN
    GRANT SELECT ON altin_yasam TO mdorm_app;
    GRANT SELECT ON altin_yasam_iz TO mdorm_app;
    REVOKE INSERT, UPDATE ON altin_yasam_iz FROM mdorm_app;
    GRANT SELECT ON altin_yasam_gecis TO mdorm_app;
  END IF;
  IF to_regclass('public.istisna_kural') IS NOT NULL THEN
    GRANT SELECT, INSERT ON istisna_kural TO mdorm_app;
    GRANT SELECT, INSERT, UPDATE ON sirket_kodu TO mdorm_app;
  END IF;
  IF to_regclass('public.steward_eslesme') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON steward_eslesme, dogrulama_istek TO mdorm_app;
  END IF;
  IF to_regclass('public.olay_kutu') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON olay_uc, izleme_kaynak, izleme_anlik TO mdorm_app;
    GRANT SELECT ON olay_kutu TO mdorm_app;
    REVOKE INSERT, UPDATE ON olay_kutu FROM mdorm_app;
    GRANT SELECT, INSERT ON izleme_uyari TO mdorm_app;
    REVOKE UPDATE ON izleme_uyari FROM mdorm_app;
  END IF;
  IF to_regclass('public.olay_durum_iz') IS NOT NULL THEN
    GRANT SELECT ON olay_durum_iz TO mdorm_app;
    REVOKE INSERT, UPDATE, DELETE ON olay_durum_iz FROM mdorm_app;
  END IF;
  IF to_regclass('public.olay_teslim') IS NOT NULL THEN
    GRANT SELECT, INSERT, UPDATE ON olay_teslim TO mdorm_app;
    GRANT SELECT ON izleme_kvkk_dayanak TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_altin_yasam_gec(text,text,text,text,text,text,text,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_altin_yasam_gec(text, text, text, text, text, text, text, timestamptz) TO mdorm_app;
  END IF;
  IF to_regclass('public.altin_yasam') IS NOT NULL THEN
    REVOKE INSERT, UPDATE, DELETE ON altin_yasam FROM mdorm_app;
    GRANT SELECT ON altin_yasam TO mdorm_app;
  END IF;
  IF to_regclass('public.altin_sozlesme') IS NOT NULL THEN
    REVOKE INSERT, UPDATE, DELETE ON altin_sozlesme FROM mdorm_app;
    GRANT SELECT ON altin_sozlesme TO mdorm_app;
  END IF;
  IF to_regclass('public.istisna_kural') IS NOT NULL THEN
    REVOKE UPDATE, DELETE ON istisna_kural FROM mdorm_app;
  END IF;
  REVOKE INSERT, UPDATE ON app_user FROM mdorm_app;
  REVOKE INSERT, UPDATE ON altin_yasam_iz FROM mdorm_app;
  IF to_regclass('public.olay_kutu') IS NOT NULL THEN
    REVOKE INSERT ON olay_kutu FROM mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_olay_koy(text,text,text,jsonb,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_olay_bekleyen(timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_giris_basarisiz(text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_giris_basarili(text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_sifre_yaz(text, text, boolean) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kullanici_durum(text, boolean) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kullanici_rol(text, text, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_parola_koy(text, text, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_parola_al(text) TO mdorm_app;
  END IF;
  IF to_regclass('public.izleme_kvkk_dayanak') IS NOT NULL THEN
    REVOKE INSERT, UPDATE, DELETE ON izleme_kvkk_dayanak FROM mdorm_app;
    GRANT SELECT ON izleme_kvkk_dayanak TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_kimlik_isle()') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_kimlik_isle() TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kullanici_ac(text, text, text, text, text, boolean) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_dayanak_oner(text, text, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_parti_onay_yaz(text, text, text, text, text, text[], text[], text, integer, date, date, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_party_yasam_esle() TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_party_onayci_kilit() TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_yasam_gec(text,text,text,text,text,text,text,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_istisna_yayinla(text, integer, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_dayanak_yayinla(text, text) TO mdorm_app;
  END IF;
  IF to_regclass('public.grup_sirket') IS NOT NULL THEN
    REVOKE ALL ON grup_sirket FROM mdorm_app;
    GRANT SELECT ON grup_sirket TO mdorm_app;
  END IF;
  IF to_regclass('public.sentetik_kayit') IS NOT NULL THEN
    REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON sentetik_kayit FROM mdorm_app;
    GRANT SELECT ON sentetik_kayit TO mdorm_app;
  END IF;
  IF to_regclass('public.sentetik_dogum') IS NOT NULL THEN
    REVOKE ALL ON sentetik_dogum FROM mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_sentetik_isaret(text,text)') IS NOT NULL THEN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_loader') THEN
      REVOKE ALL ON FUNCTION mdorm_sentetik_isaret(text, text) FROM mdorm_app;
      GRANT EXECUTE ON FUNCTION mdorm_sentetik_isaret(text, text) TO mdorm_loader;
    ELSE
      GRANT EXECUTE ON FUNCTION mdorm_sentetik_isaret(text, text) TO mdorm_app;
    END IF;
  END IF;
  IF to_regprocedure('public.mdorm_satir_dogum_yaz()') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_satir_dogum_yaz() TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_sentetik_satir(text,jsonb)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_sentetik_satir(text, jsonb) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_sentetik_bayrak_tutar(text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_sentetik_bayrak_tutar(text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_sentetik_satir_json(text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_sentetik_satir_json(text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_sentetik_ozet(jsonb)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_sentetik_ozet(jsonb) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_bilet_aktor()') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_bilet_aktor() TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_kart_ad_yaz(text,text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_kart_ad_yaz(text, text, text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_kart_onay(text,text)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_kart_onay(text, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kart_kapi(text, text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kart_metin_dus(text) TO mdorm_app;
  END IF;
  IF to_regprocedure('public.mdorm_grup_oner(text,text,text,boolean,timestamptz)') IS NOT NULL THEN
    GRANT EXECUTE ON FUNCTION mdorm_grup_oner(text, text, text, boolean, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_grup_onay(text, text, text, timestamptz) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_grup_ici_esle(text) TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_grup_esle_hepsi() TO mdorm_app;
    GRANT EXECUTE ON FUNCTION mdorm_kart_aday_bagla(text, text, text) TO mdorm_app;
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
