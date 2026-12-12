-- 0.1.156. İş ortağı riski (12 Aralık 2026 kararı): iki katman.
-- KURAL satırı: MD-DORM kurallarının ürettiği bulgular ve önerilen seviye.
-- KARAR satırı: Satınalma, Finans ya da Hukuk'un son kararı; gerekçe zorunlu, kural satırına bağlı.
-- Satırlar değiştirilemez; güncel durum son satırdır. Ölçek: DUSUK, ORTA, YUKSEK, DEGERLENDIRILMEDI.
-- Yerel hesaplara HUKUK, RISK_SATINALMA ve RISK_FINANS rolleri verilebilir.

CREATE TABLE IF NOT EXISTS party_risk (
  id text PRIMARY KEY,
  party_id text NOT NULL REFERENCES party (id),
  tur text NOT NULL CHECK (tur IN ('KURAL', 'KARAR')),
  seviye text NOT NULL CHECK (seviye IN ('DUSUK', 'ORTA', 'YUKSEK', 'DEGERLENDIRILMEDI')),
  bulgular jsonb NOT NULL DEFAULT '[]'::jsonb,
  kural_surumu text NOT NULL DEFAULT '',
  birim text CHECK (birim IN ('SATINALMA', 'FINANS', 'HUKUK')),
  gerekce text NOT NULL DEFAULT '',
  dayanak_id text REFERENCES party_risk (id),
  gecerlilik_bitis date,
  zaman timestamptz NOT NULL,
  kaydeden text NOT NULL,
  pozisyon text NOT NULL DEFAULT '',
  CHECK (tur = 'KURAL' OR (birim IS NOT NULL AND length(btrim(gerekce)) >= 10 AND dayanak_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS party_risk_party ON party_risk (party_id, tur, zaman DESC);

DROP TRIGGER IF EXISTS party_risk_no_update ON party_risk;
CREATE TRIGGER party_risk_no_update BEFORE UPDATE OR DELETE ON party_risk FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
DROP TRIGGER IF EXISTS party_risk_no_truncate ON party_risk;
CREATE TRIGGER party_risk_no_truncate BEFORE TRUNCATE ON party_risk FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();

REVOKE ALL ON party_risk FROM PUBLIC;
GRANT SELECT, INSERT ON party_risk TO mdorm_app;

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
    'KURAL_SAHIBI', 'BAGIMSIZ_GOZDEN_GECIREN', 'HUKUK', 'RISK_SATINALMA', 'RISK_FINANS'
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
    'KURAL_SAHIBI', 'BAGIMSIZ_GOZDEN_GECIREN', 'HUKUK', 'RISK_SATINALMA', 'RISK_FINANS'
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
