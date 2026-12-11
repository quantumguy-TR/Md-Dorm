-- 0.1.149. Kural yazarı ve bağımsız gözden geçiren rolleri yerel hesaplara verilebilir. 0001-0068 durur.
-- Yalnız rol listesi genişler; işlev sahipliği ve yetkileri CREATE OR REPLACE ile korunur.

CREATE OR REPLACE FUNCTION mdorm_kullanici_ac(
  p_id text, p_ad text, p_ozet text, p_rol text, p_poz text, p_must boolean
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
BEGIN
  IF p_id IS NULL OR btrim(p_ad) = '' OR p_ozet IS NULL OR p_rol IS NULL OR p_poz IS NULL THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '42501';
  END IF;
  IF p_rol NOT IN (
    'VERI_SORUMLUSU', 'ANA_VERI_BIRIMI', 'IC_DENETIM', 'BT_YONETICISI', 'VERI_YONETIMI', 'KVKK_SORUMLUSU',
    'KURAL_SAHIBI', 'BAGIMSIZ_GOZDEN_GECIREN'
  ) THEN
    RAISE EXCEPTION 'rol yok' USING ERRCODE = '42501';
  END IF;
  IF session_user = 'mdorm_app' THEN
    SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
    IF v_actor IS NULL THEN
      IF (SELECT count(*) FROM public.app_user) <> 0 OR p_rol <> 'BT_YONETICISI' THEN
        RAISE EXCEPTION 'onayci yok' USING ERRCODE = '42501';
      END IF;
    ELSIF NOT public.mdorm_rol_var(v_roller, 'BT_YONETICISI') THEN
      RAISE EXCEPTION 'onayci yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  INSERT INTO public.app_user (
    id, username, password_hash, roles, position_code, active, must_change_password, failed_count, created_at
  ) VALUES (
    p_id, p_ad, p_ozet, ARRAY[p_rol]::text[], p_poz, true, COALESCE(p_must, true), 0, clock_timestamp()
  );
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kullanici_rol(p_id text, p_rol text, p_poz text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
  IF v_actor IS NULL OR NOT public.mdorm_rol_var(v_roller, 'BT_YONETICISI') OR v_actor = p_id THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_rol NOT IN (
    'VERI_SORUMLUSU', 'ANA_VERI_BIRIMI', 'IC_DENETIM', 'BT_YONETICISI', 'VERI_YONETIMI', 'KVKK_SORUMLUSU',
    'KURAL_SAHIBI', 'BAGIMSIZ_GOZDEN_GECIREN'
  ) THEN
    RAISE EXCEPTION 'rol yok' USING ERRCODE = '42501';
  END IF;
  UPDATE public.app_user
  SET roles = ARRAY[p_rol]::text[], position_code = p_poz
  WHERE id = p_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
END;
$$;
