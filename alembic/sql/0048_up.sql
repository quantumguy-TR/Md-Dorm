-- 0.1.122. Zarf zorunlu, olay güncellemesi kapalı, kart tek tarafa kilitlenir.

ALTER TABLE contract_card ADD COLUMN IF NOT EXISTS aktivasyon_party_id text;

CREATE OR REPLACE FUNCTION mdorm_giris_basarisiz(p_id text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_n integer;
BEGIN
  UPDATE public.app_user
  SET failed_count = LEAST(failed_count + 1, 5),
      locked_until = CASE
        WHEN failed_count + 1 >= 5 THEN clock_timestamp() + interval '15 minutes'
        ELSE locked_until
      END
  WHERE id = p_id AND active;
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'giris yok' USING ERRCODE = '23503';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_giris_basarili(p_id text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  UPDATE public.app_user
  SET failed_count = 0, locked_until = NULL
  WHERE id = p_id AND active;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_koy(p_id text, p_tip text, p_konu text, p_govde jsonb, p_zaman timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_tip IS NULL OR p_tip <> lower(p_tip) OR p_tip NOT IN (
    'com.koyuncu.mdorm.taraf.guncellendi',
    'com.koyuncu.mdorm.taraf.askiya_alindi',
    'com.koyuncu.mdorm.taraf.izleme_uyarisi'
  ) THEN
    RAISE EXCEPTION 'olay kaynak' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (p_id, p_tip, p_konu, p_govde, 'BEKLIYOR', 0, p_zaman, p_zaman)
  ON CONFLICT (id) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_bekleyen(p_simdi timestamptz)
RETURNS TABLE (id text, tip text, konu text, govde jsonb, deneme integer, olusturma timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  RETURN QUERY
  SELECT o.id, o.tip, o.konu, o.govde, o.deneme, o.olusturma
  FROM public.olay_kutu o
  WHERE o.durum = 'BEKLIYOR' AND o.sonraki <= p_simdi
  ORDER BY o.olusturma
  FOR UPDATE SKIP LOCKED;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_durum(p_id text, p_durum text, p_deneme integer, p_sonraki timestamptz, p_hata text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF p_durum IS NOT NULL AND p_durum NOT IN ('BEKLIYOR', 'GONDERILDI', 'OLU') THEN
    RAISE EXCEPTION 'olay kaynak' USING ERRCODE = '42501';
  END IF;
  UPDATE public.olay_kutu
  SET durum = COALESCE(p_durum, durum),
      deneme = COALESCE(p_deneme, deneme),
      sonraki = COALESCE(p_sonraki, sonraki),
      son_hata = p_hata
  WHERE id = p_id;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_oidc_eski_duzelt() RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  r record;
  v_yeni text;
BEGIN
  FOR r IN
    SELECT id FROM public.app_user
    WHERE password_hash = 'oidc-yerel-giris-yok' AND id NOT LIKE 'oidc:%'
  LOOP
    v_yeni := 'oidc:' || md5(r.id);
    UPDATE public.app_session SET user_id = v_yeni WHERE user_id = r.id;
    UPDATE public.app_user_scope SET user_id = v_yeni WHERE user_id = r.id;
    IF to_regclass('public.app_parola_zarf') IS NOT NULL THEN
      UPDATE public.app_parola_zarf SET user_id = v_yeni WHERE user_id = r.id;
      UPDATE public.app_parola_zarf SET acan = v_yeni WHERE acan = r.id;
      UPDATE public.app_parola_zarf SET teslim_alan = v_yeni WHERE teslim_alan = r.id;
    END IF;
    UPDATE public.istisna_kural SET onaylayan = v_yeni WHERE onaylayan = r.id;
    UPDATE public.app_user
    SET id = v_yeni, kimlik_kaynak = 'oidc', kimlik_konu = r.id
    WHERE id = r.id;
  END LOOP;
  UPDATE public.app_user
  SET kimlik_kaynak = 'oidc'
  WHERE password_hash = 'oidc-yerel-giris-yok' AND kimlik_kaynak IS DISTINCT FROM 'oidc';
END;
$$;

SELECT mdorm_oidc_eski_duzelt();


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
  SELECT active INTO v_aktif FROM public.app_user
  WHERE id = v_actor AND kimlik_kaynak = 'yerel';
  IF FOUND AND v_aktif IS FALSE THEN
    RAISE EXCEPTION 'pasif kullanici' USING ERRCODE = '42501';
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
    PERFORM 1 FROM public.contract_card c
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
    FOR UPDATE;
    UPDATE public.contract_card c
    SET aktivasyon_party_id = p_party,
        party_a = CASE
          WHEN c.party_a = p_party OR c.party_b = p_party OR c.company_party_id = p_party THEN c.party_a
          ELSE p_party
        END
    WHERE c.id IN (SELECT s.contract_id FROM public.altin_sozlesme s WHERE s.mdorm_id = p_party)
      AND c.aktivasyon_party_id IS NULL
      AND NOT EXISTS (
        SELECT 1 FROM public.party px
        WHERE px.id IN (c.party_a, c.party_b, c.company_party_id) AND px.id <> p_party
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
  IF EXISTS (
    SELECT 1 FROM public.app_user
    WHERE id = v_actor AND kimlik_kaynak = 'yerel' AND NOT active
  ) THEN
    RAISE EXCEPTION 'pasif kullanici' USING ERRCODE = '42501';
  END IF;
  SELECT u.id INTO v_kayit FROM public.app_user u
  WHERE u.active AND 'VERI_YONETIMI' = ANY (u.roles) AND u.kimlik_kaynak = 'yerel' AND u.id = v_actor;
  IF v_kayit IS NULL THEN
    SELECT u.id INTO v_kayit FROM public.app_user u
    WHERE u.active AND 'VERI_YONETIMI' = ANY (u.roles)
      AND u.kimlik_kaynak = 'oidc' AND u.kimlik_konu = v_actor
      AND NOT EXISTS (
        SELECT 1 FROM public.app_user p WHERE p.id = v_actor AND p.kimlik_kaynak = 'yerel'
      );
  END IF;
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
  IF EXISTS (
    SELECT 1 FROM public.app_user
    WHERE id = v_actor AND kimlik_kaynak = 'yerel' AND NOT active
  ) THEN
    RAISE EXCEPTION 'pasif kullanici' USING ERRCODE = '42501';
  END IF;
  SELECT u.id INTO v_kayit FROM public.app_user u
  WHERE u.active AND 'KVKK_SORUMLUSU' = ANY (u.roles) AND u.kimlik_kaynak = 'yerel' AND u.id = v_actor;
  IF v_kayit IS NULL THEN
    SELECT u.id INTO v_kayit FROM public.app_user u
    WHERE u.active AND 'KVKK_SORUMLUSU' = ANY (u.roles)
      AND u.kimlik_kaynak = 'oidc' AND u.kimlik_konu = v_actor
      AND NOT EXISTS (
        SELECT 1 FROM public.app_user p WHERE p.id = v_actor AND p.kimlik_kaynak = 'yerel'
      );
  END IF;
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


DO $sahip$
DECLARE
  fn text;
  rel record;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_owner') THEN
    RAISE EXCEPTION 'kurulum durdu: mdorm_owner yok';
  END IF;
  FOREACH fn IN ARRAY ARRAY[
    'mdorm_kimlik_isle()',
    'mdorm_giris_basarisiz(text)',
    'mdorm_giris_basarili(text)',
    'mdorm_olay_koy(text,text,text,jsonb,timestamptz)',
    'mdorm_olay_bekleyen(timestamptz)',
    'mdorm_olay_durum(text,text,integer,timestamptz,text)',
    'mdorm_oidc_eski_duzelt()',
    'mdorm_yasam_gec(text,text,text,text,text,text,text,timestamptz)',
    'mdorm_istisna_yayinla(text,integer,text)',
    'mdorm_dayanak_yayinla(text,text)'
  ]
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', fn);
  END LOOP;
  IF current_user IS DISTINCT FROM 'mdorm_owner' THEN
    FOR rel IN
      SELECT c.relname FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'public' AND c.relkind = 'r'
    LOOP
      EXECUTE format('GRANT ALL ON TABLE public.%I TO mdorm_owner', rel.relname);
    END LOOP;
    FOR rel IN
      SELECT c.relname FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
      WHERE n.nspname = 'public' AND c.relkind = 'S'
    LOOP
      EXECUTE format('GRANT ALL ON SEQUENCE public.%I TO mdorm_owner', rel.relname);
    END LOOP;
  END IF;
  IF EXISTS (
    SELECT 1 FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    JOIN pg_roles r ON r.oid = p.proowner
    WHERE n.nspname = 'public' AND p.proname = 'mdorm_party_yasam_esle' AND r.rolname <> 'mdorm_owner'
  ) THEN
    ALTER FUNCTION mdorm_party_yasam_esle() OWNER TO mdorm_owner;
  END IF;
  IF NOT has_table_privilege('mdorm_owner', 'public.altin_yasam', 'INSERT') THEN
    RAISE EXCEPTION 'kurulum durdu: mdorm_owner altin_yasam yazamadi';
  END IF;
END
$sahip$;

REVOKE ALL ON FUNCTION mdorm_giris_basarisiz(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_giris_basarili(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_olay_bekleyen(timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_oidc_eski_duzelt() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_giris_basarisiz(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_giris_basarili(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_bekleyen(timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) TO mdorm_app;
DROP FUNCTION IF EXISTS mdorm_giris_sayac(text, integer, timestamptz);
REVOKE UPDATE ON olay_kutu FROM mdorm_app;
