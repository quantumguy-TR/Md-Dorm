DROP INDEX IF EXISTS altin_aday_idem;
CREATE UNIQUE INDEX altin_aday_idem_acik
  ON altin_aday (idem_anahtar)
  WHERE sonuc <> 'RED';

CREATE UNIQUE INDEX IF NOT EXISTS altin_aday_karar_oneri
  ON altin_aday_karar (aday_id)
  WHERE karar = 'ONERI';

REVOKE UPDATE ON altin_aday FROM mdorm_app;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON altin_aday_karar FROM mdorm_app;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON oznitelik_karar_kaydi FROM mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_altin_aday_acilis() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.sonuc <> 'BEKLIYOR' OR NEW.mdorm_id IS NOT NULL OR NEW.karar_veren IS NOT NULL OR NEW.oneren IS NOT NULL THEN
    RAISE EXCEPTION 'aday satiri kararli acilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS altin_aday_acilis ON altin_aday;
CREATE TRIGGER altin_aday_acilis
  BEFORE INSERT ON altin_aday
  FOR EACH ROW EXECUTE FUNCTION mdorm_altin_aday_acilis();

CREATE OR REPLACE FUNCTION mdorm_altin_karar_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('mdorm.karar_yazi', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'karar satiri dogrudan yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF TG_OP <> 'INSERT' THEN
    RAISE EXCEPTION 'karar satiri degismez' USING ERRCODE = '42501';
  END IF;
  IF NEW.karar = 'ONAY' AND NOT EXISTS (
    SELECT 1 FROM altin_aday_karar
    WHERE aday_id = NEW.aday_id
      AND karar = 'ONERI'
      AND karar_veren <> NEW.karar_veren
  ) THEN
    RAISE EXCEPTION 'onay satiri onerensiz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION mdorm_altin_aday_sonuc() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('mdorm.aday_yazi', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'aday satiri dogrudan yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF OLD.eksik_kimlik AND NOT NEW.eksik_kimlik THEN
    RAISE EXCEPTION 'eksik kimlik kaldirilamaz' USING ERRCODE = '42501';
  END IF;
  IF OLD.sonuc <> 'BEKLIYOR' AND (
    NEW.mdorm_id IS DISTINCT FROM OLD.mdorm_id
    OR NEW.oneren IS DISTINCT FROM OLD.oneren
    OR NEW.karar_veren IS DISTINCT FROM OLD.karar_veren
    OR NEW.scope_sektor IS DISTINCT FROM OLD.scope_sektor
    OR NEW.scope_firma IS DISTINCT FROM OLD.scope_firma
    OR NEW.vkn_aday IS DISTINCT FROM OLD.vkn_aday
    OR NEW.mersis_aday IS DISTINCT FROM OLD.mersis_aday
    OR NEW.tckn_aday IS DISTINCT FROM OLD.tckn_aday
    OR NEW.unvan_aday IS DISTINCT FROM OLD.unvan_aday
    OR NEW.sonuc IS DISTINCT FROM OLD.sonuc
  ) THEN
    RAISE EXCEPTION 'aday karari degismez' USING ERRCODE = '42501';
  END IF;
  IF NEW.sonuc IS DISTINCT FROM OLD.sonuc AND NEW.sonuc IN ('YENI', 'BAGLANDI', 'RED') THEN
    IF NEW.karar_veren IS NULL OR NEW.oneren IS NULL OR NEW.karar_veren = NEW.oneren THEN
      RAISE EXCEPTION 'altin aday dort goz ister' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM altin_aday_karar
      WHERE aday_id = NEW.id
        AND karar = 'ONAY'
        AND karar_veren = NEW.karar_veren
        AND karar_veren IS DISTINCT FROM NEW.oneren
        AND yontem = NEW.oneri_yontem
    ) THEN
      RAISE EXCEPTION 'altin aday onay kaydi yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION mdorm_oznitelik_karar_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  isteyen text;
BEGIN
  IF current_setting('mdorm.karar_yazi', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'karar satiri dogrudan yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF TG_OP <> 'INSERT' THEN
    RAISE EXCEPTION 'karar satiri degismez' USING ERRCODE = '42501';
  END IF;
  SELECT talep_eden INTO isteyen FROM oznitelik_tanimi WHERE id = NEW.oznitelik_id;
  IF isteyen IS NOT NULL AND isteyen = NEW.karar_veren THEN
    RAISE EXCEPTION 'onay satiri onerensiz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS oznitelik_karar_kilit ON oznitelik_karar_kaydi;
CREATE TRIGGER oznitelik_karar_kilit
  BEFORE INSERT OR UPDATE OR DELETE ON oznitelik_karar_kaydi
  FOR EACH ROW EXECUTE FUNCTION mdorm_oznitelik_karar_kilit();

CREATE OR REPLACE FUNCTION mdorm_altin_oneri(
  p_aday text, p_yontem text, p_mdorm text, p_veren text, p_now timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  v_row altin_aday%ROWTYPE;
  v_n int;
BEGIN
  IF session_user <> 'mdorm_app' THEN
    RAISE EXCEPTION 'karar yazimi uygulama rolune kapali' USING ERRCODE = '42501';
  END IF;
  IF p_yontem NOT IN ('YENI', 'BAGLA', 'RED') THEN
    RAISE EXCEPTION 'oneri yontemi yok' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO v_row FROM altin_aday WHERE id = p_aday FOR UPDATE;
  IF NOT FOUND OR v_row.sonuc <> 'BEKLIYOR' OR v_row.durum = 'ONERI' THEN
    RAISE EXCEPTION 'aday oneri cakisti' USING ERRCODE = '40001';
  END IF;
  IF v_row.eksik_kimlik AND p_yontem <> 'RED' THEN
    RAISE EXCEPTION 'eksik kimlik kaldirilamaz' USING ERRCODE = '42501';
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  PERFORM set_config('mdorm.aday_yazi', 'on', true);
  INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, mdorm_id, karar_veren, karar_zamani)
  VALUES (md5(clock_timestamp()::text || p_aday || p_veren), p_aday, 'ONERI', p_yontem, NULLIF(p_mdorm, ''), p_veren, p_now);
  UPDATE altin_aday
  SET durum = 'ONERI', oneren = p_veren, oneri_yontem = p_yontem,
      oneri_mdorm_id = NULLIF(p_mdorm, ''), oneri_zamani = p_now, guncelleme = p_now
  WHERE id = p_aday AND sonuc = 'BEKLIYOR' AND durum <> 'ONERI';
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'aday oneri cakisti' USING ERRCODE = '40001';
  END IF;
END $$;

CREATE OR REPLACE FUNCTION mdorm_altin_onay(
  p_aday text, p_veren text, p_now timestamptz, p_sonuc text,
  p_mdorm text, p_unvan text, p_yontem text, p_guven text
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  v_row altin_aday%ROWTYPE;
BEGIN
  IF session_user <> 'mdorm_app' THEN
    RAISE EXCEPTION 'karar yazimi uygulama rolune kapali' USING ERRCODE = '42501';
  END IF;
  IF p_sonuc NOT IN ('YENI', 'BAGLANDI', 'RED') OR p_veren IS NULL THEN
    RAISE EXCEPTION 'aday karari degismez' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO v_row FROM altin_aday WHERE id = p_aday FOR UPDATE;
  IF NOT FOUND OR v_row.sonuc <> 'BEKLIYOR' THEN
    RAISE EXCEPTION 'aday onay cakisti' USING ERRCODE = '40001';
  END IF;
  IF v_row.oneren IS NULL OR v_row.oneren = p_veren THEN
    RAISE EXCEPTION 'altin aday dort goz ister' USING ERRCODE = '42501';
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  PERFORM set_config('mdorm.aday_yazi', 'on', true);
  INSERT INTO altin_aday_karar (id, aday_id, karar, yontem, mdorm_id, karar_veren, karar_zamani)
  VALUES (
    md5(clock_timestamp()::text || p_aday || p_veren || 'onay'),
    p_aday, 'ONAY', v_row.oneri_yontem, NULLIF(p_mdorm, ''), p_veren, p_now
  );
  UPDATE altin_aday
  SET sonuc = p_sonuc, durum = p_sonuc, mdorm_id = NULLIF(p_mdorm, ''),
      resmi_unvan = NULLIF(p_unvan, ''), yontem = p_yontem, guven = NULLIF(p_guven, ''),
      esik = NULL, karar_veren = p_veren, karar_zamani = p_now, guncelleme = p_now
  WHERE id = p_aday;
END $$;

CREATE OR REPLACE FUNCTION mdorm_oznitelik_karar_ekle(
  p_id text, p_oznitelik text, p_karar text, p_veren text, p_now timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  IF session_user <> 'mdorm_app' THEN
    RAISE EXCEPTION 'karar yazimi uygulama rolune kapali' USING ERRCODE = '42501';
  END IF;
  IF p_karar NOT IN ('ONAY', 'RED') OR p_veren IS NULL THEN
    RAISE EXCEPTION 'karar satiri dogrudan yazilamaz' USING ERRCODE = '42501';
  END IF;
  PERFORM set_config('mdorm.karar_yazi', 'on', true);
  INSERT INTO oznitelik_karar_kaydi (id, oznitelik_id, karar, karar_veren, karar_zamani)
  VALUES (p_id, p_oznitelik, p_karar, p_veren, p_now);
END $$;

REVOKE ALL ON FUNCTION mdorm_altin_oneri(text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_altin_onay(text, text, timestamptz, text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_oznitelik_karar_ekle(text, text, text, text, timestamptz) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_altin_oneri(text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_altin_onay(text, text, timestamptz, text, text, text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_oznitelik_karar_ekle(text, text, text, text, timestamptz) TO mdorm_app;
