-- 0.1.133. Bayrak fiziksel satırın doğum kimliğine bağlıdır. Anahtar takası silmez.
-- 0001-0059 durur.

ALTER TABLE sentetik_kayit ADD COLUMN IF NOT EXISTS dogum_satir text;
ALTER TABLE sentetik_kayit ADD COLUMN IF NOT EXISTS xmin_kayit text;
ALTER TABLE sentetik_kayit ADD COLUMN IF NOT EXISTS ctid_kayit text;

DO $kolon$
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
    EXECUTE format('ALTER TABLE public.%I ADD COLUMN IF NOT EXISTS mdorm_dogum text', t);
  END LOOP;
END
$kolon$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_ozet(p_satir jsonb) RETURNS text
LANGUAGE sql IMMUTABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT encode(digest(convert_to((p_satir - 'mdorm_dogum')::text, 'UTF8'), 'sha256'), 'hex');
$$;

CREATE OR REPLACE FUNCTION mdorm_sentetik_bayrak_tutar(p_tablo text, p_kimlik text) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_ozet text;
  v_dogum bigint;
  v_dogum_satir text;
  v_xmin_kayit text;
  v_ctid_kayit text;
  v_kayit bigint;
  v_json jsonb;
  v_xmin text;
  v_ctid text;
BEGIN
  SELECT ozet, dogum, dogum_satir, xmin_kayit, ctid_kayit
    INTO v_ozet, v_dogum, v_dogum_satir, v_xmin_kayit, v_ctid_kayit
    FROM public.sentetik_kayit
   WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF NOT FOUND THEN
    RETURN false;
  END IF;
  IF v_dogum_satir IS NULL OR btrim(v_dogum_satir) = '' THEN
    RETURN false;
  END IF;
  IF v_dogum IS NULL OR v_dogum = 0 THEN
    RETURN false;
  END IF;
  SELECT dogum INTO v_kayit FROM public.sentetik_dogum WHERE tablo = p_tablo AND kimlik = p_kimlik;
  IF v_kayit IS DISTINCT FROM v_dogum THEN
    RETURN false;
  END IF;
  v_json := public.mdorm_sentetik_satir_json(p_tablo, p_kimlik);
  IF v_json IS NULL THEN
    RETURN false;
  END IF;
  IF (v_json->>'mdorm_dogum') IS DISTINCT FROM v_dogum_satir THEN
    RETURN false;
  END IF;
  EXECUTE format(
    'SELECT xmin::text, ctid::text FROM public.%I AS t WHERE public.mdorm_sentetik_kimlik(%L, to_jsonb(t)) = $1',
    p_tablo, p_tablo
  ) INTO v_xmin, v_ctid USING p_kimlik;
  IF v_xmin IS DISTINCT FROM v_xmin_kayit OR v_ctid IS DISTINCT FROM v_ctid_kayit THEN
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

CREATE OR REPLACE FUNCTION mdorm_satir_dogum_yaz() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_komut text;
  v_uid text;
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
  v_uid := gen_random_uuid()::text;
  EXECUTE format(
    'UPDATE public.%I SET mdorm_dogum = $1 WHERE ctid = $2 AND mdorm_dogum IS NULL',
    TG_TABLE_NAME
  ) USING v_uid, NEW.ctid;
  RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kimlik_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  eski jsonb := to_jsonb(OLD);
  yeni jsonb := to_jsonb(NEW);
  k text;
BEGIN
  IF TG_OP = 'UPDATE' AND eski ? 'mdorm_dogum' AND nullif(eski->>'mdorm_dogum', '') IS NOT NULL THEN
    NEW.mdorm_dogum := OLD.mdorm_dogum;
    yeni := to_jsonb(NEW);
  END IF;
  IF current_user IN ('mdorm_owner', 'mdorm_loader', 'postgres') THEN
    RETURN NEW;
  END IF;
  FOREACH k IN ARRAY ARRAY[
    'id', 'code', 'reference_code', 'standard_code', 'gtip_code', 'product_code',
    'component_code', 'registry_ref', 'party_id',
    'id_type', 'id_value', 'country', 'role_type', 'firma_no', 'sektor'
  ]
  LOOP
    IF eski ? k AND (eski->>k) IS DISTINCT FROM (yeni->>k) THEN
      RAISE EXCEPTION 'kimlik yazilamaz' USING ERRCODE = '42501';
    END IF;
  END LOOP;
  RETURN NEW;
END;
$$;

DO $kilit$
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
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_kimlik_kilit ON public.%I', t);
    EXECUTE format(
      'CREATE TRIGGER mdorm_kimlik_kilit BEFORE UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION mdorm_kimlik_kilit()',
      t
    );
  END LOOP;
END
$kilit$;

REVOKE ALL ON FUNCTION mdorm_kimlik_kilit() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_kimlik_kilit() TO mdorm_app, mdorm_loader;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_sentetik_ozet(jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_bayrak_tutar(text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_satir_dogum_yaz() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_kimlik_kilit() OWNER TO mdorm_owner;
END
$sahip$;
