CREATE TABLE mdorm_istek_nonce (
  nonce text PRIMARY KEY,
  olusturma timestamptz NOT NULL
);

REVOKE ALL ON mdorm_istek_nonce FROM PUBLIC, mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_bilet_kur(p_bilet text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF session_user = 'mdorm_app' THEN
    RAISE EXCEPTION 'bilet yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF p_bilet IS NULL OR length(p_bilet) < 32 OR p_bilet = 'dev-karar-bileti-degildir' THEN
    RAISE EXCEPTION 'bilet yazilamaz' USING ERRCODE = '42501';
  END IF;
  INSERT INTO mdorm_bilet (tek, gizli) VALUES (true, p_bilet)
  ON CONFLICT (tek) DO UPDATE SET gizli = EXCLUDED.gizli;
END $$;

CREATE OR REPLACE FUNCTION mdorm_bilet_uygun(p_bilet text) RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_gizli text;
BEGIN
  IF p_bilet IS NULL OR length(p_bilet) < 32 OR p_bilet = 'dev-karar-bileti-degildir' THEN
    RETURN false;
  END IF;
  SELECT gizli INTO v_gizli FROM mdorm_bilet WHERE tek;
  IF v_gizli IS NULL THEN
    RETURN false;
  END IF;
  RETURN encode(digest(convert_to(v_gizli, 'UTF8'), 'sha256'), 'hex')
      = encode(digest(convert_to(p_bilet, 'UTF8'), 'sha256'), 'hex');
END $$;

DROP FUNCTION IF EXISTS mdorm_istek_ac(text, text, text, text);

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
BEGIN
  IF session_user <> 'mdorm_app' THEN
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
  SELECT string_agg(value, ',' ORDER BY value) INTO v_roller
  FROM jsonb_array_elements_text(v_json->'roller') AS value;
  IF v_actor IS NULL OR v_nonce IS NULL OR v_zaman IS NULL OR v_roller IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF abs(extract(epoch FROM clock_timestamp()) - v_zaman) > 120 THEN
    RAISE EXCEPTION 'istek suresi doldu' USING ERRCODE = '42501';
  END IF;
  BEGIN
    INSERT INTO mdorm_istek_nonce (nonce, olusturma) VALUES (v_nonce, clock_timestamp());
  EXCEPTION WHEN unique_violation THEN
    RAISE EXCEPTION 'istek kullanildi' USING ERRCODE = '42501';
  END;
  DELETE FROM mdorm_istek WHERE olusturma < clock_timestamp() - interval '10 minutes';
  INSERT INTO mdorm_istek (nonce, actor, roller, pozisyon, olusturma)
  VALUES (v_nonce, v_actor, v_roller, v_pozisyon, clock_timestamp());
  PERFORM set_config('mdorm.istek', v_nonce, true);
END $$;

CREATE OR REPLACE FUNCTION mdorm_rol_var(p_roller text, p_rol text) RETURNS boolean
LANGUAGE sql
IMMUTABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT EXISTS (SELECT 1 FROM unnest(string_to_array(coalesce(p_roller, ''), ',')) AS r WHERE r = p_rol)
$$;

CREATE OR REPLACE FUNCTION mdorm_talep_eden_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.talep_eden IS DISTINCT FROM OLD.talep_eden THEN
    RAISE EXCEPTION 'talep eden degismez' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS oznitelik_talep_eden_kilit ON oznitelik_tanimi;
CREATE TRIGGER oznitelik_talep_eden_kilit
  BEFORE UPDATE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_talep_eden_kilit();

REVOKE ALL ON FUNCTION mdorm_bilet_kur(text) FROM PUBLIC, mdorm_app;
REVOKE ALL ON FUNCTION mdorm_bilet_uygun(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_istek_ac(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_bilet_uygun(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_istek_ac(text, text) TO mdorm_app;
