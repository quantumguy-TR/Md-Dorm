-- 0.1.131. Bayrak yalnız bu işlemde doğan satıra yazılır ve özeti saklanır.
-- Temizlik özeti ve doğumu yeniden kontrol eder. 0001-0057 durur.

ALTER TABLE sentetik_kayit ADD COLUMN IF NOT EXISTS ozet text;
ALTER TABLE sentetik_kayit ADD COLUMN IF NOT EXISTS dogum bigint;

CREATE TABLE IF NOT EXISTS sentetik_dogum (
  tablo text NOT NULL,
  kimlik text NOT NULL,
  dogum bigint NOT NULL,
  PRIMARY KEY (tablo, kimlik)
);

REVOKE ALL ON sentetik_dogum FROM PUBLIC;
REVOKE ALL ON sentetik_kayit FROM PUBLIC;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON sentetik_kayit FROM mdorm_app;
REVOKE ALL ON sentetik_dogum FROM mdorm_app;
GRANT SELECT ON sentetik_kayit TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_sentetik_ozet(p_satir jsonb) RETURNS text
LANGUAGE sql IMMUTABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT encode(digest(convert_to(
    coalesce(p_satir->>'title_raw', '') || '|' ||
    coalesce(p_satir->>'title', '') || '|' ||
    coalesce(p_satir->>'name', '') || '|' ||
    coalesce(p_satir->>'name_tr', '') || '|' ||
    coalesce(p_satir->>'code', '') || '|' ||
    coalesce(p_satir->>'reference_code', '') || '|' ||
    coalesce(p_satir->>'standard_code', '') || '|' ||
    coalesce(p_satir->>'gtip_code', '') || '|' ||
    coalesce(p_satir->>'product_code', '') || '|' ||
    coalesce(p_satir->>'component_code', '') || '|' ||
    coalesce(p_satir->>'registry_ref', '') || '|' ||
    coalesce(p_satir->>'basis_ref', '') || '|' ||
    coalesce(p_satir->>'gerekce', '') || '|' ||
    coalesce(p_satir->>'label', ''),
    'UTF8'), 'sha256'), 'hex');
$$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir_json(p_tablo text, p_kimlik text) RETURNS jsonb
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_json jsonb;
BEGIN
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
  END IF;
  RETURN v_json;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_bayrak_tutar(p_tablo text, p_kimlik text) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_ozet text;
  v_dogum bigint;
  v_kayit bigint;
  v_json jsonb;
BEGIN
  SELECT ozet, dogum INTO v_ozet, v_dogum
    FROM public.sentetik_kayit
   WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF NOT FOUND THEN
    RETURN false;
  END IF;
  IF v_dogum IS NULL OR v_dogum = 0 THEN
    RETURN true;
  END IF;
  SELECT dogum INTO v_kayit FROM public.sentetik_dogum WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF v_kayit IS DISTINCT FROM v_dogum THEN
    RETURN false;
  END IF;
  v_json := public.mdorm_sentetik_satir_json(p_tablo, p_kimlik);
  IF v_json IS NULL THEN
    RETURN false;
  END IF;
  IF v_ozet IS NOT NULL AND v_ozet <> '' AND v_ozet IS DISTINCT FROM public.mdorm_sentetik_ozet(v_json) THEN
    RETURN false;
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.entity_version
     WHERE entity_type = p_tablo
       AND entity_id = p_kimlik
       AND xmin::text::bigint IS DISTINCT FROM (v_dogum % 4294967296)
  ) THEN
    RETURN false;
  END IF;
  RETURN true;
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
  v_dogum bigint;
  v_ozet text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_tablo IS NULL OR p_kimlik IS NULL OR btrim(p_kimlik) = '' THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  IF EXISTS (SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = p_kimlik) THEN
    RETURN;
  END IF;
  IF p_tablo = 'contract_type' THEN
    NULL;
  ELSIF p_tablo = 'configurable_value' THEN
    NULL;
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
    NULL;
  ELSE
    RAISE EXCEPTION 'sentetik tablo' USING ERRCODE = '42501';
  END IF;
  v_json := public.mdorm_sentetik_satir_json(p_tablo, p_kimlik);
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
  IF NOT v_marker AND p_tablo = 'configurable_value' AND p_kimlik = 'SENTETIK' THEN
    RAISE EXCEPTION 'sentetik etiket' USING ERRCODE = '42501';
  END IF;
  IF NOT v_marker THEN
    RAISE EXCEPTION 'sentetik degil' USING ERRCODE = '42501';
  END IF;
  SELECT dogum INTO v_dogum FROM public.sentetik_dogum WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF v_dogum IS NULL OR v_dogum IS DISTINCT FROM txid_current() THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.entity_version
     WHERE entity_type = p_tablo
       AND entity_id = p_kimlik
       AND xmin::text::bigint IS DISTINCT FROM (txid_current() % 4294967296)
  ) THEN
    RAISE EXCEPTION 'sentetik onayli' USING ERRCODE = '42501';
  END IF;
  v_ozet := public.mdorm_sentetik_ozet(v_json);
  INSERT INTO public.sentetik_kayit (tablo, kimlik, ozet, dogum)
  VALUES (p_tablo, p_kimlik, v_ozet, v_dogum)
  ON CONFLICT (tablo, kimlik) DO NOTHING;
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
  IF p_tablo = 'configurable_value' THEN
    v_kimlik := NULLIF(p_satir->>'value_code', '');
  ELSIF p_tablo = 'contract_type' THEN
    v_kimlik := COALESCE(NULLIF(p_satir->>'code', ''), v_kimlik);
  END IF;
  IF v_kimlik IS NOT NULL AND public.mdorm_sentetik_bayrak_tutar(p_tablo, v_kimlik) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'person_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'person_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'company_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'company_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'controller_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'controller_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'processor_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'processor_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'bank_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'bank_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'broker_party_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('party', p_satir->>'broker_party_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'header_id', '') <> '' AND (
    public.mdorm_sentetik_bayrak_tutar('bom_header', p_satir->>'header_id')
    OR public.mdorm_sentetik_bayrak_tutar('routing_header', p_satir->>'header_id')
  ) THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'contract_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('contract_card', p_satir->>'contract_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'authority_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('representation_authority', p_satir->>'authority_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'employee_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('hr_employee', p_satir->>'employee_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'verbis_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('kvkk_verbis', p_satir->>'verbis_id') THEN
    RETURN true;
  END IF;
  IF COALESCE(p_satir->>'instrument_id', '') <> '' AND public.mdorm_sentetik_bayrak_tutar('finance_instrument', p_satir->>'instrument_id') THEN
    RETURN true;
  END IF;
  RETURN false;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_satir_dogum_yaz() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
BEGIN
  IF TG_OP <> 'INSERT' THEN
    RETURN NEW;
  END IF;
  IF TG_TABLE_NAME = 'contract_type' THEN
    v_kimlik := NEW.code;
  ELSIF TG_TABLE_NAME = 'configurable_value' THEN
    IF NEW.list_code IS DISTINCT FROM 'SOZLESME_TURU' THEN
      RETURN NEW;
    END IF;
    v_kimlik := NEW.value_code;
  ELSE
    v_kimlik := NEW.id;
  END IF;
  IF v_kimlik IS NULL OR btrim(v_kimlik) = '' THEN
    RETURN NEW;
  END IF;
  INSERT INTO public.sentetik_dogum (tablo, kimlik, dogum)
  VALUES (TG_TABLE_NAME, v_kimlik, txid_current())
  ON CONFLICT (tablo, kimlik) DO UPDATE SET dogum = EXCLUDED.dogum;
  RETURN NEW;
END;
$$;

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
  IF TG_OP = 'DELETE'
     AND TG_TABLE_NAME = 'entity_version'
     AND current_user IS DISTINCT FROM 'mdorm_app'
     AND current_setting('mdorm.sentetik_temizle', true) = 'on' THEN
    IF EXISTS (
      SELECT 1 FROM public.sentetik_kayit k
       WHERE k.kimlik = OLD.entity_id AND k.tablo = OLD.entity_type
    ) THEN
      RETURN OLD;
    END IF;
  END IF;
  RAISE EXCEPTION 'salt ekleme: % üzerinde % yasak', TG_TABLE_NAME, TG_OP USING ERRCODE = '42501';
END;
$$;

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
    EXECUTE format(
      'CREATE TRIGGER mdorm_dogum_yaz BEFORE INSERT ON public.%I FOR EACH ROW EXECUTE FUNCTION mdorm_satir_dogum_yaz()',
      t
    );
  END LOOP;
END
$dogum$;

REVOKE ALL ON FUNCTION mdorm_sentetik_isaret(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sentetik_ozet(jsonb) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sentetik_satir_json(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sentetik_bayrak_tutar(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sentetik_satir(text, jsonb) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_satir_dogum_yaz() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_isaret(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_ozet(jsonb) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_satir_json(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_bayrak_tutar(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_satir(text, jsonb) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_satir_dogum_yaz() TO mdorm_app;

UPDATE sentetik_kayit SET dogum = 0 WHERE dogum IS NULL;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_sentetik_isaret(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_ozet(jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir_json(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_bayrak_tutar(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_satir_dogum_yaz() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_reject_mutation() OWNER TO mdorm_owner;
  ALTER TABLE public.sentetik_dogum OWNER TO mdorm_owner;
  ALTER TABLE public.sentetik_kayit OWNER TO mdorm_owner;
END
$sahip$;
