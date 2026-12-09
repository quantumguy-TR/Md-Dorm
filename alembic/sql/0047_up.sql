-- 0.1.121. Kimlik, zarf, olay ve sahip. Sevk edilmiş 0001-0046 yükseltmesi durur.

ALTER TABLE app_user ADD COLUMN IF NOT EXISTS kimlik_kaynak text;
ALTER TABLE app_user ADD COLUMN IF NOT EXISTS kimlik_konu text;
UPDATE app_user SET kimlik_kaynak = 'yerel' WHERE kimlik_kaynak IS NULL;
ALTER TABLE app_user ALTER COLUMN kimlik_kaynak SET DEFAULT 'yerel';
ALTER TABLE app_user ALTER COLUMN kimlik_kaynak SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS app_user_oidc_konu
  ON app_user (kimlik_kaynak, kimlik_konu)
  WHERE kimlik_konu IS NOT NULL;

CREATE TABLE IF NOT EXISTS app_parola_zarf (
  id text PRIMARY KEY,
  user_id text NOT NULL REFERENCES app_user (id),
  acan text NOT NULL,
  teslim_alan text NOT NULL,
  gizli text NOT NULL,
  alindi boolean NOT NULL DEFAULT false,
  olusturma timestamptz NOT NULL
);
REVOKE ALL ON app_parola_zarf FROM PUBLIC, mdorm_app;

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

CREATE OR REPLACE FUNCTION mdorm_sifre_yaz(p_id text, p_ozet text, p_must boolean) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_kayit text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  SELECT id INTO v_kayit FROM public.app_user
  WHERE id = p_id AND (id = v_actor OR kimlik_konu = v_actor OR (
    public.mdorm_rol_var((SELECT roller FROM public.mdorm_actor()), 'BT_YONETICISI')
  ));
  IF v_actor IS NULL OR v_kayit IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  UPDATE public.app_user
  SET password_hash = p_ozet,
      must_change_password = COALESCE(p_must, false),
      password_changed_at = clock_timestamp(),
      failed_count = 0,
      locked_until = NULL
  WHERE id = p_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kullanici_durum(p_id text, p_active boolean) RETURNS void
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
  UPDATE public.app_user SET active = p_active WHERE id = p_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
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
    'VERI_SORUMLUSU', 'ANA_VERI_BIRIMI', 'IC_DENETIM', 'BT_YONETICISI', 'VERI_YONETIMI', 'KVKK_SORUMLUSU'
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

CREATE OR REPLACE FUNCTION mdorm_parola_koy(p_user text, p_teslim text, p_gizli text) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_id text;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
  IF v_actor IS NULL OR NOT public.mdorm_rol_var(v_roller, 'BT_YONETICISI') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_teslim IS NULL OR p_teslim = v_actor OR p_gizli IS NULL OR length(p_gizli) < 12 THEN
    RAISE EXCEPTION 'gorev ayriligi' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.app_user
    WHERE id = p_teslim AND active
      AND (roles && ARRAY['VERI_YONETIMI', 'KVKK_SORUMLUSU']::text[])
  ) THEN
    RAISE EXCEPTION 'gorev ayriligi' USING ERRCODE = '42501';
  END IF;
  v_id := md5(clock_timestamp()::text || v_actor || p_user);
  INSERT INTO public.app_parola_zarf (id, user_id, acan, teslim_alan, gizli, alindi, olusturma)
  VALUES (v_id, p_user, v_actor, p_teslim, p_gizli, false, clock_timestamp());
  RETURN v_id;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_parola_al(p_id text) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_gizli text;
  v_acan text;
  v_teslim text;
  v_alindi boolean;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  SELECT gizli, acan, teslim_alan, alindi INTO v_gizli, v_acan, v_teslim, v_alindi
  FROM public.app_parola_zarf WHERE id = p_id FOR UPDATE;
  IF v_actor IS NULL OR v_gizli IS NULL OR v_alindi OR v_actor = v_acan OR v_actor IS DISTINCT FROM v_teslim THEN
    RAISE EXCEPTION 'gorev ayriligi' USING ERRCODE = '42501';
  END IF;
  UPDATE public.app_parola_zarf SET alindi = true, gizli = '' WHERE id = p_id;
  RETURN v_gizli;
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

CREATE OR REPLACE FUNCTION mdorm_istisna_dogrudan_yok() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_app' AND NEW.durum = 'YAYINDA' THEN
    RAISE EXCEPTION 'istisna yayin' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS istisna_dogrudan_yok ON istisna_kural;
CREATE TRIGGER istisna_dogrudan_yok
  BEFORE INSERT ON istisna_kural
  FOR EACH ROW EXECUTE FUNCTION mdorm_istisna_dogrudan_yok();


CREATE OR REPLACE FUNCTION mdorm_party_yasam_esle() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  eski text;
  hedef text;
BEGIN
  IF pg_trigger_depth() > 1 THEN
    RETURN NEW;
  END IF;
  SELECT durum INTO eski FROM public.altin_yasam WHERE party_id = NEW.id;
  IF NEW.status IN ('PASIF', 'ARSIV') THEN
    hedef := 'pasif';
  ELSIF NEW.status = 'BLOKE' THEN
    hedef := 'askida';
  ELSIF NEW.status = 'ONAY_BEKLIYOR' THEN
    hedef := 'dogrulanmamis_aday';
  ELSE
    hedef := 'aday';
  END IF;
  IF NEW.status = 'AKTIF' AND TG_OP = 'UPDATE' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' OR eski IS NULL THEN
    INSERT INTO public.altin_yasam (party_id, durum, guncelleme)
    VALUES (NEW.id, hedef, COALESCE(NEW.recorded_at, now()))
    ON CONFLICT (party_id) DO NOTHING;
    PERFORM public.mdorm_yasam_iz(NEW.id, 'yok', hedef, 'sistem', 'PARTI', 'ilk yasam satiri', 'sistem', COALESCE(NEW.recorded_at, now()));
    RETURN NEW;
  END IF;
  IF eski IN ('askida', 'pasif') THEN
    RETURN NEW;
  END IF;
  IF public.mdorm_yasam_sira(hedef) < public.mdorm_yasam_sira(eski) AND hedef IS DISTINCT FROM eski THEN
    UPDATE public.altin_yasam SET durum = hedef, guncelleme = now() WHERE party_id = NEW.id;
    PERFORM public.mdorm_yasam_iz(NEW.id, eski, hedef, 'sistem', 'PARTI', 'asagi esleme', 'sistem', now());
  END IF;
  RETURN NEW;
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


DO $sahip$
DECLARE
  fn text;
  bozuk int;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_owner') THEN
    RAISE EXCEPTION 'kurulum durdu: mdorm_owner yok';
  END IF;
  FOREACH fn IN ARRAY ARRAY[
    'mdorm_kimlik_isle()',
    'mdorm_giris_sayac(text,integer,timestamptz)',
    'mdorm_sifre_yaz(text,text,boolean)',
    'mdorm_kullanici_durum(text,boolean)',
    'mdorm_kullanici_rol(text,text,text)',
    'mdorm_parola_koy(text,text,text)',
    'mdorm_parola_al(text)',
    'mdorm_olay_koy(text,text,text,jsonb,timestamptz)',
    'mdorm_istisna_dogrudan_yok()',
    'mdorm_party_yasam_esle()',
    'mdorm_yasam_gec(text,text,text,text,text,text,text,timestamptz)',
    'mdorm_istisna_yayinla(text,integer,text)',
    'mdorm_dayanak_yayinla(text,text)'
  ]
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', fn);
  END LOOP;
  SELECT count(*) INTO bozuk
  FROM pg_proc p
  JOIN pg_namespace n ON n.oid = p.pronamespace
  JOIN pg_roles r ON r.oid = p.proowner
  WHERE n.nspname = 'public'
    AND p.proname IN (
      'mdorm_kimlik_isle', 'mdorm_olay_koy', 'mdorm_yasam_gec', 'mdorm_parola_al'
    )
    AND r.rolname <> 'mdorm_owner';
  IF bozuk <> 0 THEN
    RAISE EXCEPTION 'kurulum durdu: islev sahibi mdorm_owner degil';
  END IF;
END
$sahip$;

REVOKE ALL ON FUNCTION mdorm_kimlik_isle() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_giris_sayac(text, integer, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sifre_yaz(text, text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kullanici_durum(text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kullanici_rol(text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_parola_koy(text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_parola_al(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_istisna_dogrudan_yok() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_kimlik_isle() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_giris_sayac(text, integer, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sifre_yaz(text, text, boolean) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kullanici_durum(text, boolean) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kullanici_rol(text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_parola_koy(text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_parola_al(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_istisna_dogrudan_yok() TO mdorm_app;

REVOKE UPDATE ON app_user FROM mdorm_app;
REVOKE INSERT, UPDATE ON altin_yasam_iz FROM mdorm_app;
REVOKE INSERT ON olay_kutu FROM mdorm_app;
