-- 0.1.123. Kartın karşı tarafı ile aktivasyon tarafı ayrılır. Sevk edilmiş 0001-0048 durur.

ALTER TABLE contract_card ADD COLUMN IF NOT EXISTS karsi_taraf_id text;
UPDATE contract_card SET karsi_taraf_id = company_party_id WHERE karsi_taraf_id IS NULL AND company_party_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS olay_durum_iz (
  id text PRIMARY KEY,
  olay_id text NOT NULL,
  onceki text NOT NULL,
  yeni text NOT NULL,
  aktor text NOT NULL,
  zaman timestamptz NOT NULL
);
REVOKE ALL ON olay_durum_iz FROM PUBLIC, mdorm_app;
GRANT SELECT ON olay_durum_iz TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_olay_durum(p_id text, p_durum text, p_deneme integer, p_sonraki timestamptz, p_hata text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_durum text;
  v_tip text;
  v_yeni text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_durum IS NOT NULL AND p_durum NOT IN ('BEKLIYOR', 'GONDERILDI', 'OLU') THEN
    RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
  END IF;
  SELECT durum, tip INTO v_durum, v_tip FROM public.olay_kutu WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'olay yok' USING ERRCODE = '23503';
  END IF;
  v_yeni := COALESCE(p_durum, v_durum);
  IF v_tip LIKE '%aktiflesti%' THEN
    IF NOT (v_durum = 'BEKLIYOR' AND v_yeni = 'GONDERILDI') THEN
      RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
    END IF;
  ELSIF NOT (v_durum = 'BEKLIYOR' AND v_yeni IN ('BEKLIYOR', 'GONDERILDI', 'OLU')) THEN
    RAISE EXCEPTION 'olay gecis' USING ERRCODE = '42501';
  END IF;
  UPDATE public.olay_kutu
  SET durum = v_yeni,
      deneme = COALESCE(p_deneme, deneme),
      sonraki = COALESCE(p_sonraki, sonraki),
      son_hata = p_hata
  WHERE id = p_id;
  INSERT INTO public.olay_durum_iz (id, olay_id, onceki, yeni, aktor, zaman)
  VALUES (md5(clock_timestamp()::text || p_id || v_actor || v_yeni), p_id, v_durum, v_yeni, v_actor, clock_timestamp());
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_yasam_gec(
  p_party text, p_yeni text, p_aktor text, p_pozisyon text, p_neden text, p_kaynak text, p_id text, p_zaman timestamptz
) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  eski text;
  karsilik text;
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_n int;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_kaynak NOT IN ('oturum', 'oidc', 'sistem', 'goc', 'clm', 'esleme') THEN
    RAISE EXCEPTION 'kaynak yok' USING ERRCODE = '22023';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.party WHERE id = p_party) THEN
    RAISE EXCEPTION 'taraf yok' USING ERRCODE = '23503';
  END IF;
  SELECT durum INTO eski FROM public.altin_yasam WHERE party_id = p_party FOR UPDATE;
  IF eski IS NULL THEN
    eski := 'yok';
  END IF;
  IF eski = p_yeni THEN
    RETURN eski;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.altin_yasam_gecis WHERE onceki = eski AND yeni = p_yeni) THEN
    RAISE EXCEPTION 'gecis yok' USING ERRCODE = '23514';
  END IF;
  IF p_yeni = 'aktif' THEN
    IF NOT EXISTS (
      SELECT 1
      FROM public.altin_sozlesme s
      JOIN public.contract_card c ON c.id = s.contract_id
      JOIN public.altin_aday a ON a.id = s.aday_id AND a.contract_id = s.contract_id
      JOIN public.altin_aday_karar k ON k.aday_id = a.id AND k.karar = 'ONAY'
      WHERE s.mdorm_id = p_party
        AND c.approved_by IS NOT NULL
        AND c.status IS DISTINCT FROM 'TASLAK'
        AND (
          c.aktivasyon_party_id = p_party
          OR (
            c.aktivasyon_party_id IS NULL
            AND NOT EXISTS (
              SELECT 1 FROM public.party px
              WHERE px.id IN (c.party_a, c.party_b)
                AND px.id <> p_party
                AND px.id IS DISTINCT FROM COALESCE(c.karsi_taraf_id, c.company_party_id)
            )
          )
        )
    ) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    IF NOT public.mdorm_rol_var(v_roller, 'VERI_YONETIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'KVKK_SORUMLUSU') THEN
      RAISE EXCEPTION 'aktivasyon onayci' USING ERRCODE = '42501';
    END IF;
    PERFORM 1 FROM public.contract_card c
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
    FOR UPDATE;
    UPDATE public.contract_card c
    SET aktivasyon_party_id = p_party
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
      AND (c.aktivasyon_party_id IS NULL OR c.aktivasyon_party_id = p_party)
      AND NOT EXISTS (
        SELECT 1 FROM public.party px
        WHERE px.id IN (c.party_a, c.party_b)
          AND px.id <> p_party
          AND px.id IS DISTINCT FROM COALESCE(c.karsi_taraf_id, c.company_party_id)
      );
    GET DIAGNOSTICS v_n = ROW_COUNT;
    IF v_n <> 1 AND NOT EXISTS (
      SELECT 1 FROM public.contract_card c
      JOIN public.altin_sozlesme s ON s.contract_id = c.id
      WHERE s.mdorm_id = p_party AND c.aktivasyon_party_id = p_party
    ) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    UPDATE public.party
    SET approved_by = v_actor,
        approved_by_position = v_pozisyon
    WHERE id = p_party;
  ELSIF NOT public.mdorm_rol_var(v_roller, 'VERI_YONETIMI') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF eski = 'yok' THEN
    INSERT INTO public.altin_yasam (party_id, durum, guncelleme) VALUES (p_party, p_yeni, p_zaman);
  ELSE
    UPDATE public.altin_yasam SET durum = p_yeni, guncelleme = p_zaman WHERE party_id = p_party;
  END IF;
  PERFORM public.mdorm_yasam_iz(p_party, eski, p_yeni, v_actor, v_pozisyon, p_neden, p_kaynak, p_zaman);
  karsilik := CASE p_yeni
    WHEN 'aday' THEN 'TASLAK'
    WHEN 'dogrulanmamis_aday' THEN 'ONAY_BEKLIYOR'
    WHEN 'aktif' THEN 'AKTIF'
    WHEN 'askida' THEN 'BLOKE'
    WHEN 'pasif' THEN 'PASIF'
    ELSE 'TASLAK'
  END;
  UPDATE public.party SET status = karsilik WHERE id = p_party AND status IS DISTINCT FROM karsilik;
  RETURN eski;
END;
$$;


DO $sahip$
DECLARE
  r record;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_owner') THEN
    RAISE EXCEPTION 'kurulum durdu: mdorm_owner yok';
  END IF;
  FOR r IN
    SELECT p.oid::regprocedure AS imza
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.prokind = 'f'
      AND pg_get_userbyid(p.proowner) IS DISTINCT FROM 'mdorm_owner'
      AND NOT EXISTS (
        SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e'
      )
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', r.imza);
  END LOOP;
  IF current_user IS DISTINCT FROM 'mdorm_owner' THEN
    FOR r IN
      SELECT c.relname, c.relkind
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'public'
        AND c.relkind IN ('r', 'p', 'S', 'v')
        AND pg_get_userbyid(c.relowner) IS DISTINCT FROM 'mdorm_owner'
    LOOP
      IF r.relkind = 'S' THEN
        EXECUTE format('ALTER SEQUENCE public.%I OWNER TO mdorm_owner', r.relname);
      ELSIF r.relkind = 'v' THEN
        EXECUTE format('ALTER VIEW public.%I OWNER TO mdorm_owner', r.relname);
      ELSE
        EXECUTE format('ALTER TABLE public.%I OWNER TO mdorm_owner', r.relname);
      END IF;
    END LOOP;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO mdorm_owner WITH GRANT OPTION', current_database());
    GRANT USAGE, CREATE ON SCHEMA public TO mdorm_owner WITH GRANT OPTION;
  END IF;
  IF EXISTS (
    SELECT 1
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.prosecdef
      AND pg_get_userbyid(p.proowner) IS DISTINCT FROM 'mdorm_owner'
      AND NOT EXISTS (
        SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e'
      )
  ) THEN
    RAISE EXCEPTION 'kurulum durdu: guvenlik tanimli islev sahibi mdorm_owner degil';
  END IF;
END
$sahip$;

DO $varsayilan$
BEGIN
  EXECUTE format('ALTER DEFAULT PRIVILEGES FOR ROLE %I REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC', current_user);
  IF current_user IS DISTINCT FROM 'mdorm_owner' THEN
    ALTER DEFAULT PRIVILEGES FOR ROLE mdorm_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
  END IF;
END
$varsayilan$;

REVOKE ALL ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) TO mdorm_app;
