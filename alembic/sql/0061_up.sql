-- 0.1.134. Katalog anahtarı kilitlenir. Kendi bayrağı tutmayan satır ebeveyn bayrağını devralmaz.
-- Silme koruması satırın kendi doğum, xmin ve ctid değerine bakar.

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
    'id', 'code', 'list_code', 'value_code',
    'reference_code', 'standard_code', 'gtip_code', 'product_code',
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

CREATE OR REPLACE FUNCTION mdorm_sentetik_fiziksel_tutar(
  p_tablo text, p_satir jsonb, p_xmin text, p_ctid text
) RETURNS boolean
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
  v_kimlik text;
BEGIN
  v_kimlik := public.mdorm_sentetik_kimlik(p_tablo, p_satir);
  IF v_kimlik IS NULL OR btrim(v_kimlik) = '' THEN
    RETURN false;
  END IF;
  SELECT ozet, dogum, dogum_satir, xmin_kayit, ctid_kayit
    INTO v_ozet, v_dogum, v_dogum_satir, v_xmin_kayit, v_ctid_kayit
    FROM public.sentetik_kayit
   WHERE tablo = p_tablo AND kimlik = v_kimlik;
  IF NOT FOUND THEN
    RETURN false;
  END IF;
  IF v_dogum_satir IS NULL OR btrim(v_dogum_satir) = '' THEN
    RETURN false;
  END IF;
  IF v_dogum IS NULL OR v_dogum = 0 THEN
    RETURN false;
  END IF;
  SELECT dogum INTO v_kayit FROM public.sentetik_dogum WHERE tablo = p_tablo AND kimlik = v_kimlik;
  IF v_kayit IS DISTINCT FROM v_dogum THEN
    RETURN false;
  END IF;
  IF (p_satir->>'mdorm_dogum') IS DISTINCT FROM v_dogum_satir THEN
    RETURN false;
  END IF;
  IF p_xmin IS DISTINCT FROM v_xmin_kayit OR p_ctid IS DISTINCT FROM v_ctid_kayit THEN
    RETURN false;
  END IF;
  IF v_ozet IS NOT NULL AND v_ozet <> '' AND v_ozet IS DISTINCT FROM public.mdorm_sentetik_ozet(p_satir) THEN
    RETURN false;
  END IF;
  IF EXISTS (
    SELECT 1 FROM public.entity_version
     WHERE entity_type = p_tablo
       AND entity_id = v_kimlik
       AND xmin::text::bigint IS DISTINCT FROM (v_dogum % 4294967296)
  ) THEN
    RETURN false;
  END IF;
  RETURN true;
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
  IF v_kimlik IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = v_kimlik
  ) THEN
    RETURN public.mdorm_sentetik_bayrak_tutar(p_tablo, v_kimlik);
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
  v_satir jsonb;
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  v_satir := to_jsonb(OLD);
  IF current_setting('mdorm.sentetik_temizle', true) = 'on' THEN
    v_kimlik := public.mdorm_sentetik_kimlik(TG_TABLE_NAME, v_satir);
    IF v_kimlik IS NOT NULL AND EXISTS (
      SELECT 1 FROM public.sentetik_kayit WHERE tablo = TG_TABLE_NAME AND kimlik = v_kimlik
    ) THEN
      IF public.mdorm_sentetik_fiziksel_tutar(TG_TABLE_NAME, v_satir, OLD.xmin::text, OLD.ctid::text) THEN
        RETURN OLD;
      END IF;
      RETURN NULL;
    END IF;
    IF public.mdorm_sentetik_satir(TG_TABLE_NAME, v_satir) THEN
      RETURN OLD;
    END IF;
  END IF;
  RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_altin_yasam_sil() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_satir jsonb;
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  v_satir := to_jsonb(OLD);
  v_kimlik := public.mdorm_sentetik_kimlik(TG_TABLE_NAME, v_satir);
  IF v_kimlik IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = TG_TABLE_NAME AND kimlik = v_kimlik
  ) THEN
    IF public.mdorm_sentetik_fiziksel_tutar(TG_TABLE_NAME, v_satir, OLD.xmin::text, OLD.ctid::text) THEN
      RETURN OLD;
    END IF;
    RETURN NULL;
  END IF;
  RETURN OLD;
END;
$$;

DO $sil$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'configurable_value', 'contract_type', 'grup_sirket', 'altin_yasam_iz', 'representation_member'
  ]
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.%I', t);
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.%I', t);
    EXECUTE format(
      'CREATE TRIGGER mdorm_sentetik_sil BEFORE DELETE ON public.%I FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard()',
      t
    );
    EXECUTE format(
      'CREATE TRIGGER mdorm_sentetik_sil_truncate BEFORE TRUNCATE ON public.%I FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard()',
      t
    );
  END LOOP;
  DROP TRIGGER IF EXISTS mdorm_altin_yasam_sil ON public.altin_yasam;
  DROP TRIGGER IF EXISTS mdorm_altin_yasam_sil_truncate ON public.altin_yasam;
  CREATE TRIGGER mdorm_altin_yasam_sil BEFORE DELETE ON public.altin_yasam
    FOR EACH ROW EXECUTE FUNCTION mdorm_altin_yasam_sil();
  CREATE TRIGGER mdorm_altin_yasam_sil_truncate BEFORE TRUNCATE ON public.altin_yasam
    FOR EACH STATEMENT EXECUTE FUNCTION mdorm_altin_yasam_sil();
END
$sil$;

REVOKE ALL ON FUNCTION mdorm_sentetik_fiziksel_tutar(text, jsonb, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_altin_yasam_sil() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_sentetik_fiziksel_tutar(text, jsonb, text, text) TO mdorm_app, mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_altin_yasam_sil() TO mdorm_app, mdorm_loader;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_kimlik_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_fiziksel_tutar(text, jsonb, text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_business_delete_guard() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_altin_yasam_sil() OWNER TO mdorm_owner;
END
$sahip$;
