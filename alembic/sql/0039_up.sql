ALTER TABLE mdorm_istek_nonce ADD COLUMN IF NOT EXISTS oturum integer;
ALTER TABLE mdorm_istek_nonce ADD COLUMN IF NOT EXISTS kullanildi boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION mdorm_rol_var(p_roller text, p_rol text) RETURNS boolean
LANGUAGE sql
IMMUTABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT CASE
    WHEN p_rol IS NULL OR p_rol = '' OR p_rol ~ '[,|[:space:]]' THEN false
    WHEN p_roller IS NULL OR p_roller ~ '[|[:space:]]' THEN false
    ELSE EXISTS (
      SELECT 1
      FROM unnest(string_to_array(p_roller, ',')) AS r
      WHERE r = p_rol AND r !~ '[,|[:space:]]'
    )
  END
$$;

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

CREATE OR REPLACE FUNCTION mdorm_istek_oturum() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_setting('mdorm.istek_temizle', true) = 'on' THEN
    RETURN OLD;
  END IF;
  UPDATE mdorm_istek_nonce
     SET kullanildi = true
   WHERE nonce = OLD.nonce
     AND oturum = pg_backend_pid()
     AND kullanildi = false
     AND olusturma >= clock_timestamp() - interval '120 seconds';
  IF NOT FOUND THEN
    RAISE EXCEPTION 'istek oturumu yok' USING ERRCODE = '42501';
  END IF;
  RETURN OLD;
END $$;

DROP TRIGGER IF EXISTS mdorm_istek_oturum ON mdorm_istek;
CREATE TRIGGER mdorm_istek_oturum
  BEFORE DELETE ON mdorm_istek
  FOR EACH ROW EXECUTE FUNCTION mdorm_istek_oturum();

DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text);
DROP FUNCTION IF EXISTS mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text);

CREATE FUNCTION mdorm_altin_onay(
  p_aday text, p_now timestamptz, p_sonuc text, p_mdorm text, p_unvan text, p_yontem text, p_guven text, p_karar text
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_row altin_aday%ROWTYPE;
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_party party%ROWTYPE;
BEGIN
  IF p_karar IS DISTINCT FROM 'ONAY' AND p_karar IS DISTINCT FROM 'RED' THEN
    RAISE EXCEPTION 'karar gecersiz' USING ERRCODE = '22023';
  END IF;
  IF p_karar = 'RED' AND p_sonuc IS DISTINCT FROM 'RED' THEN
    RAISE EXCEPTION 'karar gecersiz' USING ERRCODE = '22023';
  END IF;
  IF p_karar = 'ONAY' AND p_sonuc = 'RED' THEN
    RAISE EXCEPTION 'karar gecersiz' USING ERRCODE = '22023';
  END IF;
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_sonuc NOT IN ('YENI', 'BAGLANDI', 'RED') THEN
    RAISE EXCEPTION 'aday karari degismez' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO v_row FROM altin_aday WHERE id = p_aday FOR UPDATE;
  IF NOT FOUND OR v_row.sonuc <> 'BEKLIYOR' THEN
    RAISE EXCEPTION 'aday onay cakisti' USING ERRCODE = '40001';
  END IF;
  IF v_row.oneren IS NULL OR v_row.oneren = v_actor OR v_row.talep_eden = v_actor THEN
    RAISE EXCEPTION 'altin aday dort goz ister' USING ERRCODE = '42501';
  END IF;
  IF v_row.tur = 'GERCEK' AND NOT mdorm_rol_var(v_roller, 'KVKK_SORUMLUSU') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_row.tur <> 'GERCEK' AND NOT mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_row.eksik_kimlik AND p_sonuc <> 'RED' THEN
    RAISE EXCEPTION 'eksik kimlik yeniye gitmez' USING ERRCODE = '42501';
  END IF;
  IF v_row.oneri_yontem = 'RED' AND p_sonuc <> 'RED' THEN
    RAISE EXCEPTION 'oneri sonucu uyusmuyor' USING ERRCODE = '42501';
  END IF;
  IF v_row.oneri_yontem = 'BAGLA' AND p_sonuc NOT IN ('BAGLANDI', 'RED') THEN
    RAISE EXCEPTION 'oneri sonucu uyusmuyor' USING ERRCODE = '42501';
  END IF;
  IF v_row.oneri_yontem = 'YENI' AND p_sonuc NOT IN ('YENI', 'BAGLANDI', 'RED') THEN
    RAISE EXCEPTION 'oneri sonucu uyusmuyor' USING ERRCODE = '42501';
  END IF;
  IF p_sonuc IN ('YENI', 'BAGLANDI') THEN
    SELECT * INTO v_party FROM party WHERE id = NULLIF(p_mdorm, '') AND status = 'AKTIF';
    IF NOT FOUND THEN
      RAISE EXCEPTION 'parti kapsamda yok' USING ERRCODE = '42501';
    END IF;
    IF NOT (v_party.scope_sektor && v_row.scope_sektor AND v_party.scope_firma && v_row.scope_firma) THEN
      RAISE EXCEPTION 'parti kapsamda yok' USING ERRCODE = '42501';
    END IF;
    IF v_row.oneri_yontem = 'BAGLA' AND v_party.id IS DISTINCT FROM v_row.oneri_mdorm_id THEN
      RAISE EXCEPTION 'parti kapsamda yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  PERFORM set_config('mdorm.aday_yazi', 'on', true);
  INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, mdorm_id, karar_veren, karar_zamani)
  VALUES (
    md5(clock_timestamp()::text || p_aday || v_actor || 'onay'),
    p_aday, 'ONAY', v_row.oneri_yontem, NULLIF(p_mdorm, ''), v_actor, p_now
  );
  UPDATE altin_aday
  SET sonuc = p_sonuc, durum = p_sonuc, mdorm_id = NULLIF(p_mdorm, ''),
      resmi_unvan = NULLIF(p_unvan, ''), yontem = p_yontem, guven = NULLIF(p_guven, ''),
      esik = NULL, karar_veren = v_actor, karar_zamani = p_now, guncelleme = p_now
  WHERE id = p_aday;
  PERFORM mdorm_denetim_ekle(
    v_actor, v_pozisyon, 'ALTIN_ADAY_KARAR', 'altin-aday:' || p_aday,
    '{"contract_id":' || to_json(v_row.contract_id)::text
      || ',"sonuc":' || to_json(p_sonuc)::text
      || ',"tur":' || to_json(v_row.tur)::text
      || ',"yontem":' || to_json(p_yontem)::text || '}',
    p_now
  );
  DELETE FROM mdorm_istek WHERE nonce = current_setting('mdorm.istek', true);
END $$;

REVOKE ALL ON FUNCTION mdorm_rol_var(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_rol_var(text, text) TO mdorm_app;
REVOKE ALL ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text, text) TO mdorm_app;
