-- 0.1.128. Taslak ekleme kapı ve aktivasyon sütunu taşıyamaz. Kapı 2 onay ister.
-- mdorm_acl_kopya sahibi mdorm_owner olur. 0001-0050 durur.

CREATE OR REPLACE FUNCTION mdorm_bilet_aktor() RETURNS text
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT actor FROM mdorm_istek WHERE nonce = current_setting('mdorm.istek', true)
$$;

REVOKE ALL ON FUNCTION mdorm_bilet_aktor() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_bilet_aktor() TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_aktivasyon_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
BEGIN
  IF current_user = 'mdorm_owner' THEN
    RETURN NEW;
  END IF;
  v_actor := public.mdorm_bilet_aktor();
  IF TG_OP = 'INSERT' AND (
    NEW.status IS DISTINCT FROM 'TASLAK'
    OR NEW.approved_by IS NOT NULL
    OR NEW.approved_by_position IS NOT NULL
    OR NEW.gate1 IS DISTINCT FROM 'BEKLIYOR'
    OR NEW.gate2 IS DISTINCT FROM 'BEKLIYOR'
    OR NEW.aktivasyon_party_id IS NOT NULL
    OR NEW.aktivasyon_aday_id IS NOT NULL
    OR v_actor IS NULL
    OR NEW.requested_by IS DISTINCT FROM v_actor
  ) THEN
    RAISE EXCEPTION 'kart yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'UPDATE' AND (
    NEW.party_a IS DISTINCT FROM OLD.party_a
    OR NEW.party_b IS DISTINCT FROM OLD.party_b
    OR NEW.company_party_id IS DISTINCT FROM OLD.company_party_id
    OR NEW.karsi_taraf_id IS DISTINCT FROM OLD.karsi_taraf_id
    OR NEW.aktivasyon_party_id IS DISTINCT FROM OLD.aktivasyon_party_id
    OR NEW.aktivasyon_aday_id IS DISTINCT FROM OLD.aktivasyon_aday_id
    OR NEW.approved_by IS DISTINCT FROM OLD.approved_by
    OR NEW.approved_by_position IS DISTINCT FROM OLD.approved_by_position
    OR NEW.status IS DISTINCT FROM OLD.status
    OR NEW.gate1 IS DISTINCT FROM OLD.gate1
    OR NEW.gate2 IS DISTINCT FROM OLD.gate2
    OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
    OR NEW.requested_by_position IS DISTINCT FROM OLD.requested_by_position
    OR NEW.code IS DISTINCT FROM OLD.code
    OR NEW.type_code IS DISTINCT FROM OLD.type_code
    OR NEW.valid_to IS DISTINCT FROM OLD.valid_to
  ) THEN
    RAISE EXCEPTION 'kart yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kart_kapi(p_id text, p_kapi text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_n int;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_kapi = 'KAPI1' THEN
    IF NOT public.mdorm_rol_var(v_roller, 'HUKUK') THEN
      RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
    END IF;
    UPDATE public.contract_card
    SET gate1 = 'GECTI', status = 'KAPI2_BEKLIYOR'
    WHERE id = p_id
      AND status IS DISTINCT FROM 'TASLAK'
      AND approved_by IS NOT NULL
      AND gate1 IS DISTINCT FROM 'GECTI';
  ELSIF p_kapi = 'KAPI2' THEN
    IF NOT public.mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI') THEN
      RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
    END IF;
    UPDATE public.contract_card
    SET gate2 = 'GECTI', status = 'YURURLUKTE'
    WHERE id = p_id
      AND gate1 = 'GECTI'
      AND status IS DISTINCT FROM 'TASLAK'
      AND approved_by IS NOT NULL;
  ELSE
    RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
  END IF;
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kart_ad_yaz(p_id text, p_party text, p_aday text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_n int;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  UPDATE public.contract_card
  SET aktivasyon_party_id = NULLIF(p_party, ''),
      aktivasyon_aday_id = NULLIF(p_aday, '')
  WHERE id = p_id
    AND status = 'TASLAK'
    AND approved_by IS NULL
    AND gate1 = 'BEKLIYOR'
    AND gate2 = 'BEKLIYOR'
    AND aktivasyon_party_id IS NULL
    AND aktivasyon_aday_id IS NULL
    AND requested_by = v_actor
    AND (
      (NULLIF(p_party, '') IS NOT NULL AND NULLIF(p_aday, '') IS NULL AND (party_a = p_party OR party_b = p_party))
      OR (NULLIF(p_aday, '') IS NOT NULL AND NULLIF(p_party, '') IS NULL AND (party_a = p_aday OR party_b = p_aday))
    );
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'kart ad' USING ERRCODE = '42501';
  END IF;
END;
$$;

REVOKE ALL ON FUNCTION mdorm_kart_ad_yaz(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_kart_ad_yaz(text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_aktivasyon_kilit() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_kapi(text, text) TO mdorm_app;

DO $sahip$
BEGIN
  IF to_regclass('public.mdorm_acl_kopya') IS NOT NULL THEN
    ALTER TABLE public.mdorm_acl_kopya OWNER TO mdorm_owner;
  END IF;
  ALTER FUNCTION mdorm_bilet_aktor() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_kart_ad_yaz(text, text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_aktivasyon_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_kart_kapi(text, text) OWNER TO mdorm_owner;
END
$sahip$;
