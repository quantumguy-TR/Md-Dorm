CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE mdorm_bilet (
  tek boolean PRIMARY KEY DEFAULT true CHECK (tek),
  gizli text NOT NULL
);

CREATE TABLE mdorm_istek (
  nonce text PRIMARY KEY,
  actor text NOT NULL,
  roller text NOT NULL,
  pozisyon text NOT NULL,
  olusturma timestamptz NOT NULL
);

REVOKE ALL ON mdorm_bilet, mdorm_istek FROM PUBLIC, mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_bilet_kur(p_bilet text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF session_user = 'mdorm_app' THEN
    RAISE EXCEPTION 'bilet yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF p_bilet IS NULL OR length(p_bilet) < 16 THEN
    RAISE EXCEPTION 'bilet yazilamaz' USING ERRCODE = '42501';
  END IF;
  INSERT INTO mdorm_bilet (tek, gizli) VALUES (true, p_bilet)
  ON CONFLICT (tek) DO UPDATE SET gizli = EXCLUDED.gizli;
END $$;

CREATE OR REPLACE FUNCTION mdorm_istek_ac(p_imza text, p_actor text, p_roller text, p_pozisyon text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_bilet text;
  v_beklenen text;
  v_nonce text;
BEGIN
  IF session_user <> 'mdorm_app' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_actor IS NULL OR btrim(p_actor) = '' OR p_roller IS NULL OR p_pozisyon IS NULL OR p_imza IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT gizli INTO v_bilet FROM mdorm_bilet WHERE tek;
  IF v_bilet IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  v_beklenen := encode(digest(convert_to(v_bilet || '|' || p_actor || '|' || p_roller || '|' || p_pozisyon, 'UTF8'), 'sha256'), 'hex');
  IF v_beklenen IS DISTINCT FROM p_imza THEN
    RAISE EXCEPTION 'istek imzasi yok' USING ERRCODE = '42501';
  END IF;
  DELETE FROM mdorm_istek WHERE olusturma < clock_timestamp() - interval '10 minutes';
  v_nonce := encode(digest(convert_to(clock_timestamp()::text || random()::text || p_actor, 'UTF8'), 'sha256'), 'hex');
  INSERT INTO mdorm_istek (nonce, actor, roller, pozisyon, olusturma)
  VALUES (v_nonce, p_actor, p_roller, p_pozisyon, clock_timestamp());
  PERFORM set_config('mdorm.istek', v_nonce, true);
END $$;

CREATE OR REPLACE FUNCTION mdorm_actor() RETURNS TABLE (actor text, roller text, pozisyon text)
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
  SELECT actor, roller, pozisyon FROM mdorm_istek WHERE nonce = current_setting('mdorm.istek', true)
$$;

CREATE OR REPLACE FUNCTION mdorm_denetim_ekle(
  p_actor text, p_pozisyon text, p_action text, p_ref text, p_detail text, p_now timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_seq bigint;
  v_prev text;
  v_at text;
  v_payload text;
  v_hash text;
BEGIN
  PERFORM pg_advisory_xact_lock(71001);
  SELECT seq, row_hash INTO v_seq, v_prev FROM audit_log ORDER BY seq DESC LIMIT 1;
  IF v_seq IS NULL THEN
    v_seq := 1;
    v_prev := '';
  ELSE
    v_seq := v_seq + 1;
    v_prev := coalesce(v_prev, '');
  END IF;
  v_at := to_char(p_now AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"');
  v_payload := '{"action":' || to_json(p_action)::text
    || ',"actor":' || to_json(p_actor)::text
    || ',"actor_position_code":' || to_json(p_pozisyon)::text
    || ',"at":' || to_json(v_at)::text
    || ',"detail":' || p_detail
    || ',"object_ref":' || to_json(p_ref)::text
    || ',"seq":' || v_seq::text || '}';
  v_hash := encode(digest(convert_to(v_prev || v_payload, 'UTF8'), 'sha256'), 'hex');
  INSERT INTO audit_log (seq, at, actor, actor_position_code, action, object_ref, detail, prev_hash, row_hash)
  VALUES (v_seq, p_now, p_actor, p_pozisyon, p_action, p_ref, p_detail::jsonb, NULLIF(v_prev, ''), v_hash);
END $$;

DROP FUNCTION IF EXISTS mdorm_altin_oneri(text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_altin_onay(text, text, timestamptz, text, text, text, text, text);
DROP FUNCTION IF EXISTS mdorm_oznitelik_karar_ekle(text, text, text, text, timestamptz);

CREATE OR REPLACE FUNCTION mdorm_altin_oneri(p_aday text, p_yontem text, p_mdorm text, p_now timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_row altin_aday%ROWTYPE;
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_n int;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_yontem NOT IN ('YENI', 'BAGLA', 'RED') THEN
    RAISE EXCEPTION 'oneri yontemi yok' USING ERRCODE = '42501';
  END IF;
  IF position('VERI_SORUMLUSU' in v_roller) = 0 AND position('KVKK_SORUMLUSU' in v_roller) = 0 THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO v_row FROM altin_aday WHERE id = p_aday FOR UPDATE;
  IF NOT FOUND OR v_row.sonuc <> 'BEKLIYOR' OR v_row.durum = 'ONERI' THEN
    RAISE EXCEPTION 'aday oneri cakisti' USING ERRCODE = '40001';
  END IF;
  IF v_row.tur = 'GERCEK' AND position('KVKK_SORUMLUSU' in v_roller) = 0 THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_row.eksik_kimlik AND p_yontem <> 'RED' THEN
    RAISE EXCEPTION 'eksik kimlik yeniye gitmez' USING ERRCODE = '42501';
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  PERFORM set_config('mdorm.aday_yazi', 'on', true);
  INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, mdorm_id, karar_veren, karar_zamani)
  VALUES (md5(clock_timestamp()::text || p_aday || v_actor), p_aday, 'ONERI', p_yontem, NULLIF(p_mdorm, ''), v_actor, p_now);
  UPDATE altin_aday
  SET durum = 'ONERI', oneren = v_actor, oneri_yontem = p_yontem,
      oneri_mdorm_id = NULLIF(p_mdorm, ''), oneri_zamani = p_now, guncelleme = p_now
  WHERE id = p_aday AND sonuc = 'BEKLIYOR' AND durum <> 'ONERI';
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'aday oneri cakisti' USING ERRCODE = '40001';
  END IF;
  PERFORM mdorm_denetim_ekle(
    v_actor, v_pozisyon, 'ALTIN_ADAY_ONERI', 'altin-aday:' || p_aday,
    '{"tur":' || to_json(v_row.tur)::text || ',"yontem":' || to_json(p_yontem)::text || '}',
    p_now
  );
  DELETE FROM mdorm_istek WHERE nonce = current_setting('mdorm.istek', true);
END $$;

CREATE OR REPLACE FUNCTION mdorm_altin_onay(
  p_aday text, p_now timestamptz, p_sonuc text, p_mdorm text, p_unvan text, p_yontem text, p_guven text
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
  IF v_row.tur = 'GERCEK' AND position('KVKK_SORUMLUSU' in v_roller) = 0 THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF v_row.tur <> 'GERCEK' AND position('ANA_VERI_BIRIMI' in v_roller) = 0 THEN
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

CREATE OR REPLACE FUNCTION mdorm_oznitelik_karar_ekle(p_id text, p_oznitelik text, p_karar text, p_now timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_isteyen text;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM mdorm_actor();
  IF v_actor IS NULL OR position('ANA_VERI_BIRIMI' in v_roller) = 0 THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_karar NOT IN ('ONAY', 'RED') THEN
    RAISE EXCEPTION 'karar satiri dogrudan yazilamaz' USING ERRCODE = '42501';
  END IF;
  SELECT talep_eden INTO v_isteyen FROM oznitelik_tanimi WHERE id = p_oznitelik;
  IF v_isteyen IS NULL OR v_isteyen = v_actor THEN
    RAISE EXCEPTION 'onay satiri onerensiz' USING ERRCODE = '42501';
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  INSERT INTO oznitelik_karar_kaydi (id, oznitelik_id, karar, karar_veren, karar_zamani)
  VALUES (p_id, p_oznitelik, p_karar, v_actor, p_now);
  PERFORM mdorm_denetim_ekle(
    v_actor, v_pozisyon, 'OZNITELIK_KARAR', 'oznitelik_tanimi:' || p_oznitelik,
    '{"karar":' || to_json(p_karar)::text || '}',
    p_now
  );
  DELETE FROM mdorm_istek WHERE nonce = current_setting('mdorm.istek', true);
END $$;

REVOKE ALL ON FUNCTION mdorm_bilet_kur(text) FROM PUBLIC, mdorm_app;
REVOKE ALL ON FUNCTION mdorm_istek_ac(text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_actor() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_denetim_ekle(text, text, text, text, text, timestamptz) FROM PUBLIC, mdorm_app;
REVOKE ALL ON FUNCTION mdorm_altin_oneri(text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_oznitelik_karar_ekle(text, text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_istek_ac(text, text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_altin_oneri(text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, timestamptz, text, text, text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_oznitelik_karar_ekle(text, text, text, timestamptz) TO mdorm_app;
