-- 0048 geri alınınca 0047 işlevleri durur.

DROP FUNCTION IF EXISTS mdorm_oidc_eski_duzelt();
DROP FUNCTION IF EXISTS mdorm_olay_bekleyen(timestamptz);
DROP FUNCTION IF EXISTS mdorm_olay_durum(text, text, integer, timestamptz, text);
DROP FUNCTION IF EXISTS mdorm_giris_basarili(text);
DROP FUNCTION IF EXISTS mdorm_giris_basarisiz(text);
ALTER TABLE contract_card DROP COLUMN IF EXISTS aktivasyon_party_id;

CREATE OR REPLACE FUNCTION mdorm_kimlik_isle() RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_id text;
  v_aktif boolean;
  v_ad text;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' OR v_roller IS NULL OR v_pozisyon IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  v_id := 'oidc:' || md5(v_actor);
  SELECT active INTO v_aktif FROM public.app_user
  WHERE kimlik_kaynak = 'oidc' AND kimlik_konu = v_actor;
  IF FOUND AND v_aktif IS FALSE THEN
    RAISE EXCEPTION 'pasif kullanici' USING ERRCODE = '42501';
  END IF;
  v_ad := 'k:' || md5(v_actor);
  INSERT INTO public.app_user (
    id, username, password_hash, roles, position_code, active, must_change_password,
    failed_count, created_at, kimlik_kaynak, kimlik_konu
  ) VALUES (
    v_id, v_ad, 'oidc-yerel-giris-yok', string_to_array(v_roller, ','), v_pozisyon,
    true, false, 0, clock_timestamp(), 'oidc', v_actor
  )
  ON CONFLICT (id) DO UPDATE
  SET roles = EXCLUDED.roles,
      position_code = EXCLUDED.position_code
  WHERE app_user.active;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'pasif kullanici' USING ERRCODE = '42501';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_giris_sayac(p_id text, p_failed integer, p_kilit timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  UPDATE public.app_user
  SET failed_count = GREATEST(p_failed, 0),
      locked_until = p_kilit
  WHERE id = p_id AND active;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_koy(p_id text, p_tip text, p_konu text, p_govde jsonb, p_zaman timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF p_tip LIKE '%aktiflesti%' THEN
    RAISE EXCEPTION 'olay kaynak' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (p_id, p_tip, p_konu, p_govde, 'BEKLIYOR', 0, p_zaman, p_zaman)
  ON CONFLICT (id) DO NOTHING;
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
          c.party_a = p_party OR c.party_b = p_party OR c.company_party_id = p_party
          OR (
            NOT EXISTS (SELECT 1 FROM public.party px WHERE px.id = c.party_a AND px.id <> p_party)
            AND NOT EXISTS (SELECT 1 FROM public.party py WHERE py.id = c.party_b AND py.id <> p_party)
            AND (
              c.company_party_id IS NULL
              OR c.company_party_id = p_party
              OR NOT EXISTS (SELECT 1 FROM public.party pz WHERE pz.id = c.company_party_id AND pz.id <> p_party)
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
    UPDATE public.contract_card c
    SET party_a = p_party
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
      AND c.party_a IS DISTINCT FROM p_party
      AND c.party_b IS DISTINCT FROM p_party
      AND (c.company_party_id IS NULL OR c.company_party_id IS DISTINCT FROM p_party)
      AND NOT EXISTS (SELECT 1 FROM public.party px WHERE px.id = c.party_a AND px.id <> p_party)
      AND NOT EXISTS (SELECT 1 FROM public.party py WHERE py.id = c.party_b AND py.id <> p_party);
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

CREATE OR REPLACE FUNCTION mdorm_istisna_yayinla(p_id text, p_surum integer, p_onay text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  oneren text;
  v_actor text;
  v_kayit text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT u.id INTO v_kayit FROM public.app_user u
  WHERE u.active AND 'VERI_YONETIMI' = ANY (u.roles)
    AND (u.id = v_actor OR (u.kimlik_kaynak = 'oidc' AND u.kimlik_konu = v_actor))
  ORDER BY CASE WHEN u.kimlik_konu = v_actor THEN 0 ELSE 1 END
  LIMIT 1;
  IF v_kayit IS NULL THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
  SELECT k.oneren INTO oneren FROM public.istisna_kural k WHERE k.id = p_id AND k.surum = p_surum;
  IF oneren IS NULL THEN
    RAISE EXCEPTION 'istisna yok' USING ERRCODE = '23503';
  END IF;
  IF v_actor = oneren THEN
    RAISE EXCEPTION 'istisna onayci' USING ERRCODE = '42501';
  END IF;
  UPDATE public.istisna_kural SET durum = 'IPTAL'
  WHERE id = p_id AND surum <> p_surum AND durum = 'YAYINDA';
  UPDATE public.istisna_kural SET durum = 'YAYINDA', onaylayan = v_kayit
  WHERE id = p_id AND surum = p_surum AND durum = 'ONAY_BEKLIYOR';
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_dayanak_yayinla(p_id text, p_onay text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  oneren text;
  v_actor text;
  v_kayit text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT u.id INTO v_kayit FROM public.app_user u
  WHERE u.active AND 'KVKK_SORUMLUSU' = ANY (u.roles)
    AND (u.id = v_actor OR (u.kimlik_kaynak = 'oidc' AND u.kimlik_konu = v_actor))
  ORDER BY CASE WHEN u.kimlik_konu = v_actor THEN 0 ELSE 1 END
  LIMIT 1;
  IF v_kayit IS NULL THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
  SELECT d.oneren INTO oneren FROM public.izleme_kvkk_dayanak d WHERE d.id = p_id;
  IF oneren IS NULL OR v_actor = oneren THEN
    RAISE EXCEPTION 'dayanak onayci' USING ERRCODE = '42501';
  END IF;
  UPDATE public.izleme_kvkk_dayanak
  SET durum = 'YAYINDA', gecerli = true, onaylayan = v_kayit
  WHERE id = p_id AND durum = 'ONAY_BEKLIYOR';
END;
$$;

GRANT UPDATE ON olay_kutu TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_giris_sayac(text, integer, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
