-- 0.1.132. Çocuk satır kendi bayrağıyla silinir. Damga yalnız gerçek eklemede yazılır.
-- Bilet, sahip oturumundan yükleyici rolüne geçilince de açılır. Uygulama rolü işaret yazamaz.
-- İşaret işlevini yalnız mdorm_loader çalıştırır. 0001-0058 durur.

ALTER TABLE sentetik_dogum ADD COLUMN IF NOT EXISTS komut text;

DO $rol$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_loader') THEN
    RAISE EXCEPTION 'mdorm_loader yok. deploy/sql/03_yukleyici_rol.sql superuser ile calismali';
  END IF;
END
$rol$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_kimlik(p_tablo text, p_satir jsonb) RETURNS text
LANGUAGE sql IMMUTABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT CASE p_tablo
    WHEN 'party_identifier' THEN coalesce(p_satir->>'party_id', '') || '|' || coalesce(p_satir->>'id_type', '') || '|' || btrim(coalesce(p_satir->>'country', ''))
    WHEN 'party_role' THEN coalesce(p_satir->>'party_id', '') || '|' || coalesce(p_satir->>'role_type', '')
    WHEN 'party_company_link' THEN coalesce(p_satir->>'party_id', '') || '|' || coalesce(p_satir->>'firma_no', '') || '|' || btrim(coalesce(p_satir->>'sektor', ''))
    WHEN 'altin_yasam' THEN nullif(p_satir->>'party_id', '')
    WHEN 'contract_type' THEN nullif(p_satir->>'code', '')
    WHEN 'configurable_value' THEN nullif(p_satir->>'value_code', '')
    ELSE coalesce(nullif(p_satir->>'id', ''), nullif(p_satir->>'code', ''))
  END;
$$;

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
    coalesce(p_satir->>'label', '') || '|' ||
    coalesce(p_satir->>'party_id', '') || '|' ||
    coalesce(p_satir->>'id_type', '') || '|' ||
    coalesce(p_satir->>'id_value', '') || '|' ||
    coalesce(p_satir->>'role_type', '') || '|' ||
    coalesce(p_satir->>'firma_no', '') || '|' ||
    coalesce(p_satir->>'company_party_id', '') || '|' ||
    coalesce(p_satir->>'created_by', ''),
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
  ELSIF p_tablo = 'party_identifier' THEN
    SELECT to_jsonb(t) INTO v_json FROM public.party_identifier t
     WHERE t.party_id = split_part(p_kimlik, '|', 1)
       AND t.id_type = split_part(p_kimlik, '|', 2)
       AND btrim(t.country::text) = split_part(p_kimlik, '|', 3);
  ELSIF p_tablo = 'party_role' THEN
    SELECT to_jsonb(t) INTO v_json FROM public.party_role t
     WHERE t.party_id = split_part(p_kimlik, '|', 1)
       AND t.role_type = split_part(p_kimlik, '|', 2);
  ELSIF p_tablo = 'party_company_link' THEN
    SELECT to_jsonb(t) INTO v_json FROM public.party_company_link t
     WHERE t.party_id = split_part(p_kimlik, '|', 1)
       AND t.firma_no = split_part(p_kimlik, '|', 2)
       AND btrim(t.sektor::text) = split_part(p_kimlik, '|', 3);
  ELSIF p_tablo = 'altin_yasam' THEN
    SELECT to_jsonb(t) INTO v_json FROM public.altin_yasam t WHERE t.party_id = p_kimlik;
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
    'intellectual_property', 'altin_yasam_iz'
  ) THEN
    EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE id = $1', p_tablo)
      INTO v_json USING p_kimlik;
  END IF;
  RETURN v_json;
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
  v_xmin bigint;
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
    'party', 'party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz',
    'grup_sirket', 'contract_card', 'representation_authority', 'org_unit',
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
    OR COALESCE(v_json->>'id_value', '') LIKE 'SENTETIK-%'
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
  IF NOT v_marker AND p_tablo IN ('party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz') THEN
    SELECT true INTO v_marker FROM public.party p
     WHERE p.id = v_json->>'party_id' AND p.title_raw LIKE 'SENTETİK%';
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
  EXECUTE format(
    'SELECT xmin::text::bigint FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
    p_tablo, p_tablo
  ) INTO v_xmin USING p_kimlik;
  IF v_xmin IS DISTINCT FROM (txid_current() % 4294967296) THEN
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
  v_kimlik := public.mdorm_sentetik_kimlik(p_tablo, p_satir);
  IF v_kimlik IS NOT NULL AND public.mdorm_sentetik_bayrak_tutar(p_tablo, v_kimlik) THEN
    RETURN true;
  END IF;
  IF p_tablo IN ('party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz') THEN
    RETURN false;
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

CREATE OR REPLACE FUNCTION mdorm_business_delete_guard() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  IF current_setting('mdorm.sentetik_temizle', true) = 'on'
     AND public.mdorm_sentetik_satir(TG_TABLE_NAME, to_jsonb(OLD)) THEN
    RETURN OLD;
  END IF;
  IF current_setting('mdorm.sentetik_temizle', true) = 'on' THEN
    v_kimlik := public.mdorm_sentetik_kimlik(TG_TABLE_NAME, to_jsonb(OLD));
    IF v_kimlik IS NOT NULL AND EXISTS (
      SELECT 1 FROM public.sentetik_kayit WHERE tablo = TG_TABLE_NAME AND kimlik = v_kimlik
    ) THEN
      RETURN NULL;
    END IF;
  END IF;
  RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_satir_dogum_yaz() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_komut text;
BEGIN
  IF TG_TABLE_NAME = 'configurable_value' AND (to_jsonb(NEW)->>'list_code') IS DISTINCT FROM 'SOZLESME_TURU' THEN
    RETURN NULL;
  END IF;
  v_kimlik := public.mdorm_sentetik_kimlik(TG_TABLE_NAME, to_jsonb(NEW));
  IF v_kimlik IS NULL OR btrim(v_kimlik) = '' THEN
    RETURN NULL;
  END IF;
  EXECUTE format(
    'SELECT cmin::text FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
    TG_TABLE_NAME, TG_TABLE_NAME
  ) INTO v_komut USING v_kimlik;
  INSERT INTO public.sentetik_dogum (tablo, kimlik, dogum, komut)
  VALUES (TG_TABLE_NAME, v_kimlik, txid_current(), v_komut)
  ON CONFLICT (tablo, kimlik) DO UPDATE SET dogum = EXCLUDED.dogum, komut = EXCLUDED.komut;
  RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_ebeveyn_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user IN ('mdorm_owner', 'mdorm_loader', 'postgres') THEN
    RETURN NEW;
  END IF;
  IF NEW.party_id IS DISTINCT FROM OLD.party_id THEN
    RAISE EXCEPTION 'ebeveyn yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DO $dogum$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'party', 'party_identifier', 'party_role', 'party_company_link', 'altin_yasam', 'altin_yasam_iz',
    'grup_sirket', 'contract_card', 'representation_authority', 'org_unit',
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
      'CREATE TRIGGER mdorm_dogum_yaz AFTER INSERT ON public.%I FOR EACH ROW EXECUTE FUNCTION mdorm_satir_dogum_yaz()',
      t
    );
  END LOOP;
  DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_identifier;
  DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_role;
  DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_company_link;
  DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON altin_yasam;
  DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON altin_yasam_iz;
  CREATE TRIGGER mdorm_ebeveyn_kilit BEFORE UPDATE OF party_id ON party_identifier
    FOR EACH ROW EXECUTE FUNCTION mdorm_ebeveyn_kilit();
  CREATE TRIGGER mdorm_ebeveyn_kilit BEFORE UPDATE OF party_id ON party_role
    FOR EACH ROW EXECUTE FUNCTION mdorm_ebeveyn_kilit();
  CREATE TRIGGER mdorm_ebeveyn_kilit BEFORE UPDATE OF party_id ON party_company_link
    FOR EACH ROW EXECUTE FUNCTION mdorm_ebeveyn_kilit();
  CREATE TRIGGER mdorm_ebeveyn_kilit BEFORE UPDATE OF party_id ON altin_yasam
    FOR EACH ROW EXECUTE FUNCTION mdorm_ebeveyn_kilit();
  CREATE TRIGGER mdorm_ebeveyn_kilit BEFORE UPDATE OF party_id ON altin_yasam_iz
    FOR EACH ROW EXECUTE FUNCTION mdorm_ebeveyn_kilit();
END
$dogum$;

REVOKE ALL ON FUNCTION mdorm_sentetik_isaret(text, text) FROM PUBLIC, mdorm_app;
REVOKE ALL ON FUNCTION mdorm_sentetik_kimlik(text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_isaret(text, text) TO mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_kimlik(text, jsonb) TO mdorm_app, mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_satir_dogum_yaz() TO mdorm_app, mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_ebeveyn_kilit() TO mdorm_app, mdorm_loader;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_sentetik_kimlik(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_ozet(jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir_json(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_isaret(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_business_delete_guard() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_satir_dogum_yaz() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_ebeveyn_kilit() OWNER TO mdorm_owner;
END
$sahip$;

CREATE OR REPLACE FUNCTION mdorm_istek_ac(p_govde text, p_imza text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_bilet text;
  v_beklenen text;
  v_json jsonb;
  v_zaman bigint;
  v_nonce text;
  v_actor text;
  v_pozisyon text;
  v_roller text;
  v_kullanildi boolean;
  v_oturum integer;
  v_olusturma timestamptz;
BEGIN
  IF session_user NOT IN ('mdorm_app', 'mdorm_owner', 'mdorm_loader') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_govde IS NULL OR p_imza IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT gizli INTO v_bilet FROM mdorm_bilet WHERE tek;
  IF v_bilet IS NULL OR v_bilet = 'dev-karar-bileti-degildir' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  v_beklenen := encode(hmac(convert_to(p_govde, 'UTF8'), convert_to(v_bilet, 'UTF8'), 'sha256'), 'hex');
  IF v_beklenen IS DISTINCT FROM lower(p_imza) THEN
    RAISE EXCEPTION 'istek imzasi yok' USING ERRCODE = '42501';
  END IF;
  v_json := p_govde::jsonb;
  v_zaman := (v_json->>'zaman')::bigint;
  v_nonce := v_json->>'nonce';
  v_actor := v_json->>'actor';
  v_pozisyon := v_json->>'pozisyon';
  IF EXISTS (
    SELECT 1 FROM jsonb_array_elements_text(v_json->'roller') AS value
    WHERE value IS NULL OR value = '' OR value ~ '[,|[:space:]]'
  ) THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT string_agg(value, ',' ORDER BY value) INTO v_roller
  FROM jsonb_array_elements_text(v_json->'roller') AS value;
  IF v_actor IS NULL OR v_nonce IS NULL OR v_zaman IS NULL OR v_roller IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_actor ~ '[,|[:space:]]' OR v_nonce ~ '[,|[:space:]]' OR v_pozisyon ~ '[,|[:space:]]' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_zaman > extract(epoch FROM clock_timestamp()) + 5
     OR extract(epoch FROM clock_timestamp()) - v_zaman > 60 THEN
    RAISE EXCEPTION 'istek suresi doldu' USING ERRCODE = '42501';
  END IF;
  DELETE FROM mdorm_istek_nonce
  WHERE olusturma < clock_timestamp() - interval '120 seconds';
  SELECT kullanildi, oturum, olusturma INTO v_kullanildi, v_oturum, v_olusturma
  FROM mdorm_istek_nonce WHERE nonce = v_nonce;
  IF FOUND THEN
    IF v_kullanildi OR v_oturum IS DISTINCT FROM pg_backend_pid()
       OR v_olusturma < clock_timestamp() - interval '120 seconds' THEN
      RAISE EXCEPTION 'istek kullanildi' USING ERRCODE = '42501';
    END IF;
  ELSE
    INSERT INTO mdorm_istek_nonce (nonce, olusturma, oturum, kullanildi)
    VALUES (v_nonce, clock_timestamp(), pg_backend_pid(), false);
  END IF;
  PERFORM set_config('mdorm.istek_temizle', 'on', true);
  DELETE FROM mdorm_istek WHERE olusturma < clock_timestamp() - interval '10 minutes' OR nonce = v_nonce;
  PERFORM set_config('mdorm.istek_temizle', 'off', true);
  INSERT INTO mdorm_istek (nonce, actor, roller, pozisyon, olusturma)
  VALUES (v_nonce, v_actor, v_roller, v_pozisyon, clock_timestamp());
  PERFORM set_config('mdorm.istek', v_nonce, true);
END $$;

