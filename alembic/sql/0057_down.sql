-- 0.1.130 iniş. 0056 bayrak yazımı ve ebeveyn eşlemesi geri gelir.
-- Bu iniş INSERT yetkisini uygulamaya geri verir. Temizleme bu revizyonda çalıştırılmaz.

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir(p_tablo text, p_satir jsonb) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_ebeveyn text;
BEGIN
  v_kimlik := COALESCE(NULLIF(p_satir->>'id', ''), NULLIF(p_satir->>'code', ''));
  IF v_kimlik IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = v_kimlik
  ) THEN
    RETURN true;
  END IF;
  v_ebeveyn := COALESCE(
    NULLIF(p_satir->>'party_id', ''),
    NULLIF(p_satir->>'person_party_id', ''),
    NULLIF(p_satir->>'company_party_id', ''),
    NULLIF(p_satir->>'controller_party_id', ''),
    NULLIF(p_satir->>'processor_party_id', ''),
    NULLIF(p_satir->>'bank_party_id', ''),
    NULLIF(p_satir->>'broker_party_id', ''),
    NULLIF(p_satir->>'header_id', ''),
    NULLIF(p_satir->>'contract_id', ''),
    NULLIF(p_satir->>'authority_id', ''),
    NULLIF(p_satir->>'employee_id', ''),
    NULLIF(p_satir->>'verbis_id', ''),
    NULLIF(p_satir->>'instrument_id', '')
  );
  IF v_ebeveyn IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE kimlik = v_ebeveyn
  ) THEN
    RETURN true;
  END IF;
  RETURN false;
END;
$$;

GRANT INSERT ON sentetik_kayit TO mdorm_app;
DROP FUNCTION IF EXISTS mdorm_sentetik_isaret(text, text);
