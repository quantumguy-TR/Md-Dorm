-- 0058 bayrak gövdesi kolonlar düşmeden geri gelir. 0059 bu işlevi yeniden tanımlamaz.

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

-- 0060 inişi kimlik kilidini kaldırır. 0059_up ardından kolonları düşürür.

DO $kilit$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT c.relname
      FROM pg_trigger t
      JOIN pg_class c ON c.oid = t.tgrelid
     WHERE t.tgname = 'mdorm_kimlik_kilit' AND NOT t.tgisinternal
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_kimlik_kilit ON public.%I', r.relname);
  END LOOP;
END
$kilit$;

DROP FUNCTION IF EXISTS mdorm_kimlik_kilit();