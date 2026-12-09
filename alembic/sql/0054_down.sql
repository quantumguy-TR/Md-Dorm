-- 0.1.128 iniş. 0053 tetiği ve kapı işlevi geri gelir. Tablo sahibi mdorm_owner kalır.

DROP FUNCTION IF EXISTS mdorm_kart_ad_yaz(text, text, text);
DROP FUNCTION IF EXISTS mdorm_bilet_aktor();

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
