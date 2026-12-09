-- 0.1.129 iniş. Bayrak tablosu düşer. Kapı ve tetik 0054 haline, satır tanıma 0055 haline döner.

-- Kapısı sıfırlanan eski taslak geri yazılmaz. 0040 ile taze kurulum eşitlemesi bu inişte yoktur.

DROP TABLE IF EXISTS sentetik_kayit;

CREATE OR REPLACE FUNCTION mdorm_sentetik_satir(p_tablo text, p_satir jsonb) RETURNS boolean
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_party text;
  v_baslik text;
BEGIN
  IF COALESCE(p_satir->>'title_raw', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'title', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'name', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'name_tr', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'city', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'reference_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'standard_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'gtip_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'product_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'component_code', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'registry_ref', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'id_value', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'basis_ref', '') LIKE 'SENTETIK-%'
     OR COALESCE(p_satir->>'gerekce', '') LIKE 'SENTETİK%'
     OR COALESCE(p_satir->>'label', '') LIKE 'SENTETİK%'
  THEN
    RETURN true;
  END IF;
  v_party := COALESCE(
    p_satir->>'party_id',
    p_satir->>'person_party_id',
    p_satir->>'company_party_id',
    p_satir->>'controller_party_id',
    p_satir->>'processor_party_id',
    p_satir->>'bank_party_id',
    p_satir->>'broker_party_id'
  );
  IF v_party IS NOT NULL THEN
    SELECT title_raw INTO v_baslik FROM public.party WHERE id = v_party;
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'header_id', '') <> '' THEN
    SELECT title INTO v_baslik FROM public.bom_header WHERE id = p_satir->>'header_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
    SELECT title INTO v_baslik FROM public.routing_header WHERE id = p_satir->>'header_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'authority_id', '') <> '' THEN
    SELECT basis_ref INTO v_baslik FROM public.representation_authority WHERE id = p_satir->>'authority_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'contract_id', '') <> '' THEN
    SELECT code INTO v_baslik FROM public.contract_card WHERE id = p_satir->>'contract_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'instrument_id', '') <> '' THEN
    SELECT reference_code INTO v_baslik FROM public.finance_instrument WHERE id = p_satir->>'instrument_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'verbis_id', '') <> '' THEN
    SELECT registry_ref INTO v_baslik FROM public.kvkk_verbis WHERE id = p_satir->>'verbis_id';
    IF v_baslik LIKE 'SENTETIK-%' THEN
      RETURN true;
    END IF;
  END IF;
  IF COALESCE(p_satir->>'employee_id', '') <> '' THEN
    SELECT p.title_raw INTO v_baslik
      FROM public.hr_employee e
      JOIN public.party p ON p.id = e.party_id
     WHERE e.id = p_satir->>'employee_id';
    IF v_baslik LIKE 'SENTETİK%' THEN
      RETURN true;
    END IF;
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
