-- 0.1.127. Kart yazısı uygulama rolüne kapalıdır. Aday bağlama aynı kontrolü taşır.

CREATE TABLE IF NOT EXISTS mdorm_acl_kopya (
  fn oid PRIMARY KEY,
  imza text NOT NULL,
  tanim text NOT NULL,
  acl_yok boolean NOT NULL
);
INSERT INTO mdorm_acl_kopya (fn, imza, tanim, acl_yok)
SELECT p.oid, p.oid::regprocedure::text, pg_get_functiondef(p.oid), p.proacl IS NULL
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
  AND p.prokind = 'f'
  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
  AND NOT EXISTS (SELECT 1 FROM mdorm_acl_kopya)
ON CONFLICT (fn) DO NOTHING;
REVOKE ALL ON mdorm_acl_kopya FROM PUBLIC, mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_aktivasyon_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_owner' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' AND (
    NEW.status IS DISTINCT FROM 'TASLAK'
    OR NEW.approved_by IS NOT NULL
    OR NEW.approved_by_position IS NOT NULL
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
  ) THEN
    RAISE EXCEPTION 'kart yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_aktivasyon_kilit ON contract_card;
CREATE TRIGGER mdorm_aktivasyon_kilit
  BEFORE INSERT OR UPDATE ON contract_card
  FOR EACH ROW EXECUTE FUNCTION mdorm_aktivasyon_kilit();

CREATE OR REPLACE FUNCTION mdorm_kart_onay(p_id text, p_pos text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_n int;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' OR p_pos IS NULL OR btrim(p_pos) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  UPDATE public.contract_card
  SET status = 'KAPI1_BEKLIYOR',
      version = version + 1,
      approved_by = v_actor,
      approved_by_position = p_pos
  WHERE id = p_id
    AND status = 'TASLAK'
    AND approved_by IS NULL
    AND requested_by IS DISTINCT FROM v_actor;
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'kart onay' USING ERRCODE = '42501';
  END IF;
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
    WHERE id = p_id AND status IS DISTINCT FROM 'TASLAK' AND gate1 IS DISTINCT FROM 'GECTI';
  ELSIF p_kapi = 'KAPI2' THEN
    IF NOT public.mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI') THEN
      RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
    END IF;
    UPDATE public.contract_card
    SET gate2 = 'GECTI', status = 'YURURLUKTE'
    WHERE id = p_id AND gate1 = 'GECTI';
  ELSE
    RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
  END IF;
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'kart kapi' USING ERRCODE = '42501';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kart_metin_dus(p_id text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  UPDATE public.contract_card
  SET gate1 = 'BEKLIYOR', gate2 = 'BEKLIYOR', status = 'KAPI1_BEKLIYOR'
  WHERE id = p_id AND gate1 = 'GECTI';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kart_aday_bagla(p_kart text, p_aday text, p_party text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_n int;
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM public.altin_aday a
    WHERE a.id = p_aday
      AND a.contract_id = p_kart
      AND a.mdorm_id = p_party
      AND a.sonuc = 'YENI'
  ) THEN
    RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
  END IF;
  PERFORM 1 FROM public.contract_card WHERE id = p_kart FOR UPDATE;
  UPDATE public.contract_card
  SET aktivasyon_party_id = p_party,
      party_a = CASE WHEN party_a = p_aday THEN p_party ELSE party_a END,
      party_b = CASE WHEN party_b = p_aday THEN p_party ELSE party_b END
  WHERE id = p_kart
    AND aktivasyon_aday_id = p_aday
    AND (aktivasyon_party_id IS NULL OR aktivasyon_party_id = p_party)
    AND karsi_taraf_id IS DISTINCT FROM p_party
    AND approved_by IS NOT NULL
    AND status IS DISTINCT FROM 'TASLAK';
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
  END IF;
END;
$$;

REVOKE ALL ON FUNCTION mdorm_kart_onay(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kart_kapi(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kart_metin_dus(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kart_aday_bagla(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_aktivasyon_kilit() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_onay(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_kapi(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_metin_dus(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_aday_bagla(text, text, text) TO mdorm_app;

DO $sahip$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT p.oid::regprocedure AS imza
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.prokind = 'f'
      AND pg_get_userbyid(p.proowner) IS DISTINCT FROM 'mdorm_owner'
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', r.imza);
  END LOOP;
  IF to_regclass('public.mdorm_acl_kopya') IS NOT NULL THEN
    ALTER TABLE public.mdorm_acl_kopya OWNER TO mdorm_owner;
  END IF;
END
$sahip$;
