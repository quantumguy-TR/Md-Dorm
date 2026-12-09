-- 0058 inişi 0057 işlevlerini geri koyar. Uygulama INSERT yetkisi açılmaz.
-- 0056 inişi o yetkiyi açar; o revizyonda temizle çalıştırılmaz.

DO $dogum$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'party', 'grup_sirket', 'contract_card', 'representation_authority', 'org_unit',
    'bank_master', 'collection_channel', 'cash_position', 'finance_instrument',
    'cost_snapshot', 'price_node', 'quality_standard', 'brand', 'location',
    'logistics_service', 'customs_file', 'shared_service', 'hr_position', 'hr_employee',
    'training_catalog', 'rotation_record', 'payroll_reference', 'reporting_node',
    'product', 'bom_header', 'bom_line', 'routing_header', 'routing_operation',
    'product_lifecycle', 'fixed_asset', 'contract_template', 'contract_critical_date',
    'contract_obligation', 'contract_collateral_link', 'authority_document',
    'license_permit', 'kvkk_verbis', 'kvkk_processor_agreement', 'legal_dispute',
    'intellectual_property', 'contract_type', 'configurable_value'
  ]
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_dogum_yaz ON public.%I', t);
  END LOOP;
END
$dogum$;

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

CREATE OR REPLACE FUNCTION mdorm_sentetik_isaret(p_tablo text, p_kimlik text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_json jsonb;
  v_yazar text;
  v_marker boolean := false;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_tablo IS NULL OR p_kimlik IS NULL OR btrim(p_kimlik) = '' THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  IF p_tablo = 'contract_type' THEN
    SELECT to_jsonb(t) INTO v_json FROM public.contract_type t WHERE t.code = p_kimlik;
  ELSIF p_tablo = 'configurable_value' THEN
    SELECT to_jsonb(c) INTO v_json FROM public.configurable_value c
     WHERE c.list_code = 'SOZLESME_TURU' AND c.value_code = p_kimlik;
  ELSIF p_tablo IN (
    'party', 'grup_sirket', 'contract_card', 'representation_authority', 'org_unit',
    'bank_master', 'collection_channel', 'cash_position', 'finance_instrument',
    'cost_snapshot', 'price_node', 'quality_standard', 'brand', 'location',
    'logistics_service', 'customs_file', 'shared_service', 'hr_position', 'hr_employee',
    'training_catalog', 'rotation_record', 'payroll_reference', 'reporting_node',
    'product', 'bom_header', 'bom_line', 'routing_header', 'routing_operation',
    'product_lifecycle', 'fixed_asset', 'contract_template', 'contract_critical_date',
    'contract_obligation', 'contract_collateral_link', 'authority_document',
    'license_permit', 'kvkk_verbis', 'kvkk_processor_agreement', 'legal_dispute',
    'intellectual_property'
  ) THEN
    EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE id = $1', p_tablo)
      INTO v_json USING p_kimlik;
  ELSE
    RAISE EXCEPTION 'sentetik tablo' USING ERRCODE = '42501';
  END IF;
  IF v_json IS NULL THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  v_yazar := COALESCE(v_json->>'requested_by', v_json->>'oneren', v_json->>'created_by');
  IF v_yazar IS NOT NULL AND v_yazar IS DISTINCT FROM v_actor THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  v_marker := COALESCE(v_json->>'title_raw', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'title', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'name', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'name_tr', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'reference_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'standard_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'gtip_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'product_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'component_code', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'registry_ref', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'basis_ref', '') LIKE 'SENTETIK-%'
    OR COALESCE(v_json->>'gerekce', '') LIKE 'SENTETİK%'
    OR COALESCE(v_json->>'label', '') LIKE 'SENTETİK%';
  IF NOT v_marker AND p_tablo = 'hr_employee' THEN
    SELECT true INTO v_marker FROM public.hr_employee e
      JOIN public.party p ON p.id = e.party_id
     WHERE e.id = p_kimlik AND e.requested_by = v_actor AND p.title_raw LIKE 'SENTETİK%';
  END IF;
  IF NOT v_marker AND p_tablo = 'rotation_record' THEN
    SELECT true INTO v_marker FROM public.rotation_record r
      JOIN public.hr_employee e ON e.id = r.employee_id
      JOIN public.party p ON p.id = e.party_id
     WHERE r.id = p_kimlik AND r.requested_by = v_actor AND p.title_raw LIKE 'SENTETİK%';
  END IF;
  IF NOT v_marker AND p_tablo IN ('contract_critical_date', 'contract_collateral_link') THEN
    EXECUTE format(
      'SELECT true FROM public.%I k JOIN public.contract_card c ON c.id = k.contract_id WHERE k.id = $1 AND k.requested_by = $2 AND c.code LIKE ''SENTETIK-%%''',
      p_tablo
    ) INTO v_marker USING p_kimlik, v_actor;
  END IF;
  IF NOT v_marker AND p_tablo = 'kvkk_processor_agreement' THEN
    SELECT true INTO v_marker FROM public.kvkk_processor_agreement a
      JOIN public.kvkk_verbis v ON v.id = a.verbis_id
     WHERE a.id = p_kimlik AND a.requested_by = v_actor AND v.registry_ref LIKE 'SENTETIK-%';
  END IF;
  IF NOT v_marker THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.sentetik_kayit (tablo, kimlik) VALUES (p_tablo, p_kimlik)
  ON CONFLICT DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir(p_tablo text, p_satir jsonb) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
BEGIN
  v_kimlik := COALESCE(NULLIF(p_satir->>'id', ''), NULLIF(p_satir->>'code', ''));
  IF v_kimlik IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = v_kimlik
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'person_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'person_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'company_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'company_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'controller_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'controller_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'processor_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'processor_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'bank_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'bank_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'broker_party_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'party' AND kimlik = p_satir->>'broker_party_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'header_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit
     WHERE tablo IN ('bom_header', 'routing_header') AND kimlik = p_satir->>'header_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'contract_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'contract_card' AND kimlik = p_satir->>'contract_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'authority_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'representation_authority' AND kimlik = p_satir->>'authority_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'employee_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'hr_employee' AND kimlik = p_satir->>'employee_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'verbis_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'kvkk_verbis' AND kimlik = p_satir->>'verbis_id'
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'instrument_id', '') <> '' AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = 'finance_instrument' AND kimlik = p_satir->>'instrument_id'
  ) THEN
    RETURN true;
  END IF;
  RETURN false;
END;
$$;

DROP FUNCTION IF EXISTS mdorm_satir_dogum_yaz();
DROP FUNCTION IF EXISTS mdorm_sentetik_bayrak_tutar(text, text);
DROP FUNCTION IF EXISTS mdorm_sentetik_satir_json(text, text);
DROP FUNCTION IF EXISTS mdorm_sentetik_ozet(jsonb);
DROP TABLE IF EXISTS sentetik_dogum;
ALTER TABLE sentetik_kayit DROP COLUMN IF EXISTS ozet;
ALTER TABLE sentetik_kayit DROP COLUMN IF EXISTS dogum;

REVOKE ALL ON FUNCTION mdorm_sentetik_isaret(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_isaret(text, text) TO mdorm_app;
REVOKE ALL ON FUNCTION mdorm_sentetik_satir(text, jsonb) FROM mdorm_app;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_sentetik_isaret(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_reject_mutation() OWNER TO mdorm_owner;
END
$sahip$;
