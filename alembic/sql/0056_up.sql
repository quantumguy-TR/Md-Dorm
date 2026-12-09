-- 0.1.129. Sentetik kayıt bayrağı, kapı 2 hukuk durumu, kart geçerlilik kilidi.
-- 0001-0050 durur.

CREATE TABLE IF NOT EXISTS sentetik_kayit (
  tablo text NOT NULL,
  kimlik text NOT NULL,
  PRIMARY KEY (tablo, kimlik)
);

REVOKE ALL ON sentetik_kayit FROM PUBLIC;
GRANT SELECT, INSERT ON sentetik_kayit TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir(p_tablo text, p_satir jsonb) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_kimlik text;
  v_ebeveyn text;
BEGIN
  v_kimlik := COALESCE(NULLIF(p_satir->>'id', ''), NULLIF(p_satir->>'code', ''));
  IF v_kimlik IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE tablo = p_tablo AND kimlik = v_kimlik
  ) THEN
    RETURN true;
  END IF;
  v_ebeveyn := COALESCE(
    NULLIF(p_satir->>'party_id', ''),
    NULLIF(p_satir->>'person_party_id', ''),
    NULLIF(p_satir->>'company_party_id', ''),
    NULLIF(p_satir->>'controller_party_id', ''),
    NULLIF(p_satir->>'processor_party_id', ''),
    NULLIF(p_satir->>'bank_party_id', ''),
    NULLIF(p_satir->>'broker_party_id', ''),
    NULLIF(p_satir->>'header_id', ''),
    NULLIF(p_satir->>'contract_id', ''),
    NULLIF(p_satir->>'authority_id', ''),
    NULLIF(p_satir->>'employee_id', ''),
    NULLIF(p_satir->>'verbis_id', ''),
    NULLIF(p_satir->>'instrument_id', '')
  );
  IF v_ebeveyn IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.sentetik_kayit WHERE kimlik = v_ebeveyn
  ) THEN
    RETURN true;
  END IF;
  RETURN false;
END;
$$;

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
    OR NEW.valid_from IS DISTINCT FROM OLD.valid_from
    OR NEW.valid_to IS DISTINCT FROM OLD.valid_to
    OR NEW.version IS DISTINCT FROM OLD.version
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
      AND status = 'KAPI2_BEKLIYOR'
      AND gate1 = 'GECTI'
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

UPDATE public.contract_card
SET gate1 = 'BEKLIYOR',
    gate2 = 'BEKLIYOR'
WHERE status IN ('TASLAK', 'KAPI1_BEKLIYOR')
  AND (gate1 IS DISTINCT FROM 'BEKLIYOR' OR gate2 IS DISTINCT FROM 'BEKLIYOR');

DO $sahip$
BEGIN
  ALTER TABLE public.sentetik_kayit OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_sentetik_satir(text, jsonb) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_aktivasyon_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_kart_kapi(text, text) OWNER TO mdorm_owner;
END
$sahip$;
