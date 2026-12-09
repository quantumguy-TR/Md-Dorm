-- 0060 gövdeleri. 0059_up bunlardan satir ve korumayı yeniden yazar.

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
