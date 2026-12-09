-- 0059 inişi 0058 işlevlerine döner. Rol ve ebeveyn kilidi kalkar.
-- 0058_up bu dosyadan sonra yeniden uygulanır.

DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_identifier;
DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_role;
DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON party_company_link;
DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON altin_yasam;
DROP TRIGGER IF EXISTS mdorm_ebeveyn_kilit ON altin_yasam_iz;

DO $dogum$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT c.relname
      FROM pg_trigger t
      JOIN pg_class c ON c.oid = t.tgrelid
     WHERE t.tgname = 'mdorm_dogum_yaz' AND NOT t.tgisinternal
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS mdorm_dogum_yaz ON public.%I', r.relname);
  END LOOP;
END
$dogum$;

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

DROP FUNCTION IF EXISTS mdorm_ebeveyn_kilit();
ALTER TABLE sentetik_dogum DROP COLUMN IF EXISTS komut;

REVOKE ALL ON FUNCTION mdorm_sentetik_isaret(text, text) FROM mdorm_loader;
REVOKE ALL ON FUNCTION mdorm_satir_dogum_yaz() FROM mdorm_loader;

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
  v_kullanildi boolean;
  v_oturum integer;
  v_olusturma timestamptz;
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
  IF EXISTS (
    SELECT 1 FROM jsonb_array_elements_text(v_json->'roller') AS value
    WHERE value IS NULL OR value = '' OR value ~ '[,|[:space:]]'
  ) THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT string_agg(value, ',' ORDER BY value) INTO v_roller
  FROM jsonb_array_elements_text(v_json->'roller') AS value;
  IF v_actor IS NULL OR v_nonce IS NULL OR v_zaman IS NULL OR v_roller IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_actor ~ '[,|[:space:]]' OR v_nonce ~ '[,|[:space:]]' OR v_pozisyon ~ '[,|[:space:]]' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_zaman > extract(epoch FROM clock_timestamp()) + 5
     OR extract(epoch FROM clock_timestamp()) - v_zaman > 60 THEN
    RAISE EXCEPTION 'istek suresi doldu' USING ERRCODE = '42501';
  END IF;
  DELETE FROM mdorm_istek_nonce
  WHERE olusturma < clock_timestamp() - interval '120 seconds';
  SELECT kullanildi, oturum, olusturma INTO v_kullanildi, v_oturum, v_olusturma
  FROM mdorm_istek_nonce WHERE nonce = v_nonce;
  IF FOUND THEN
    IF v_kullanildi OR v_oturum IS DISTINCT FROM pg_backend_pid()
       OR v_olusturma < clock_timestamp() - interval '120 seconds' THEN
      RAISE EXCEPTION 'istek kullanildi' USING ERRCODE = '42501';
    END IF;
  ELSE
    INSERT INTO mdorm_istek_nonce (nonce, olusturma, oturum, kullanildi)
    VALUES (v_nonce, clock_timestamp(), pg_backend_pid(), false);
  END IF;
  PERFORM set_config('mdorm.istek_temizle', 'on', true);
  DELETE FROM mdorm_istek WHERE olusturma < clock_timestamp() - interval '10 minutes' OR nonce = v_nonce;
  PERFORM set_config('mdorm.istek_temizle', 'off', true);
  INSERT INTO mdorm_istek (nonce, actor, roller, pozisyon, olusturma)
  VALUES (v_nonce, v_actor, v_roller, v_pozisyon, clock_timestamp());
  PERFORM set_config('mdorm.istek', v_nonce, true);
END $$;

