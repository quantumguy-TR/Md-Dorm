-- 0.1.128. Sentetik satır temizliği. İşaret taşımayan satır silinemez.
-- 0001-0050 durur. Bayrak yokken eski koruma durur.

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir(p_tablo text, p_satir jsonb) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_party text;
  v_baslik text;
BEGIN
  IF COALESCE(p_satir->>'title_raw', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'title', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'name', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'name_tr', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'city', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'reference_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'standard_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'gtip_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'product_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'component_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'registry_ref', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'id_value', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'basis_ref', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'gerekce', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'label', '') LIKE 'SENTETİK%'
  THEN
    RETURN true;
  END IF;
  v_party := COALESCE(
    p_satir->>'party_id',
    p_satir->>'person_party_id',
    p_satir->>'company_party_id',
    p_satir->>'controller_party_id',
    p_satir->>'processor_party_id',
    p_satir->>'bank_party_id',
    p_satir->>'broker_party_id'
  );
  IF v_party IS NOT NULL THEN
    SELECT title_raw INTO v_baslik FROM public.party WHERE id = v_party;
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'header_id', '') <> '' THEN
    SELECT title INTO v_baslik FROM public.bom_header WHERE id = p_satir->>'header_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
    SELECT title INTO v_baslik FROM public.routing_header WHERE id = p_satir->>'header_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'authority_id', '') <> '' THEN
    SELECT basis_ref INTO v_baslik FROM public.representation_authority WHERE id = p_satir->>'authority_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'contract_id', '') <> '' THEN
    SELECT code INTO v_baslik FROM public.contract_card WHERE id = p_satir->>'contract_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'instrument_id', '') <> '' THEN
    SELECT reference_code INTO v_baslik FROM public.finance_instrument WHERE id = p_satir->>'instrument_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'verbis_id', '') <> '' THEN
    SELECT registry_ref INTO v_baslik FROM public.kvkk_verbis WHERE id = p_satir->>'verbis_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'employee_id', '') <> '' THEN
    SELECT p.title_raw INTO v_baslik
      FROM public.hr_employee e
      JOIN public.party p ON p.id = e.party_id
     WHERE e.id = p_satir->>'employee_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
  END IF;
  RETURN false;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_business_delete_guard() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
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
  RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
END;
$$;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_business_delete_guard() OWNER TO mdorm_owner;
END
$sahip$;
