-- 0047 geri alınınca 0046 işlevleri ve yetkileri durur.

DROP TRIGGER IF EXISTS istisna_dogrudan_yok ON istisna_kural;
DROP FUNCTION IF EXISTS mdorm_istisna_dogrudan_yok();
DROP FUNCTION IF EXISTS mdorm_olay_koy(text, text, text, jsonb, timestamptz);
DROP FUNCTION IF EXISTS mdorm_parola_al(text);
DROP FUNCTION IF EXISTS mdorm_parola_koy(text, text, text);
DROP FUNCTION IF EXISTS mdorm_kullanici_rol(text, text, text);
DROP FUNCTION IF EXISTS mdorm_kullanici_durum(text, boolean);
DROP FUNCTION IF EXISTS mdorm_sifre_yaz(text, text, boolean);
DROP FUNCTION IF EXISTS mdorm_giris_sayac(text, integer, timestamptz);
DROP TABLE IF EXISTS app_parola_zarf;
DROP INDEX IF EXISTS app_user_oidc_konu;
ALTER TABLE app_user DROP COLUMN IF EXISTS kimlik_konu;
ALTER TABLE app_user DROP COLUMN IF EXISTS kimlik_kaynak;

CREATE OR REPLACE FUNCTION mdorm_kimlik_isle() RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_pozisyon text;
  v_ad text;
BEGIN
  SELECT actor, roller, pozisyon INTO v_actor, v_roller, v_pozisyon FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' OR v_roller IS NULL OR v_pozisyon IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  v_ad := 'k:' || md5(v_actor);
  INSERT INTO public.app_user (
    id, username, password_hash, roles, position_code, active, must_change_password, failed_count, created_at
  ) VALUES (
    v_actor, v_ad, 'oidc-yerel-giris-yok', string_to_array(v_roller, ','), v_pozisyon,
    true, false, 0, clock_timestamp()
  )
  ON CONFLICT (id) DO UPDATE
  SET roles = EXCLUDED.roles,
      position_code = EXCLUDED.position_code,
      active = true;
END;
$$;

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
    PERFORM public.mdorm_yasam_iz(NEW.id, 'yok', hedef, 'sistem', 'PARTI', 'ilk yasam satiri', 'esleme', COALESCE(NEW.recorded_at, now()));
    RETURN NEW;
  END IF;
  IF eski IN ('askida', 'pasif') THEN
    RETURN NEW;
  END IF;
  IF public.mdorm_yasam_sira(hedef) < public.mdorm_yasam_sira(eski) AND hedef IS DISTINCT FROM eski THEN
    UPDATE public.altin_yasam SET durum = hedef, guncelleme = now() WHERE party_id = NEW.id;
    PERFORM public.mdorm_yasam_iz(NEW.id, eski, hedef, 'sistem', 'PARTI', 'asagi esleme', 'esleme', now());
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
    ) THEN
      RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
    END IF;
    IF NOT public.mdorm_rol_var(v_roller, 'VERI_YONETIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'ANA_VERI_BIRIMI')
       AND NOT public.mdorm_rol_var(v_roller, 'KVKK_SORUMLUSU') THEN
      RAISE EXCEPTION 'aktivasyon onayci' USING ERRCODE = '42501';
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
  PERFORM public.mdorm_yasam_iz(p_party, eski, p_yeni, v_actor, v_pozisyon, p_neden, 'oturum', p_zaman);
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
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.app_user
    WHERE id = v_actor AND active AND 'VERI_YONETIMI' = ANY (roles)
  ) THEN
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
  UPDATE public.istisna_kural SET durum = 'YAYINDA', onaylayan = v_actor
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
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.app_user
    WHERE id = v_actor AND active AND 'KVKK_SORUMLUSU' = ANY (roles)
  ) THEN
    RAISE EXCEPTION 'onayci yok' USING ERRCODE = '23503';
  END IF;
  SELECT d.oneren INTO oneren FROM public.izleme_kvkk_dayanak d WHERE d.id = p_id;
  IF oneren IS NULL OR v_actor = oneren THEN
    RAISE EXCEPTION 'dayanak onayci' USING ERRCODE = '42501';
  END IF;
  UPDATE public.izleme_kvkk_dayanak
  SET durum = 'YAYINDA', gecerli = true, onaylayan = v_actor
  WHERE id = p_id AND durum = 'ONAY_BEKLIYOR';
END;
$$;

GRANT UPDATE ON app_user TO mdorm_app;
GRANT SELECT, INSERT ON altin_yasam_iz TO mdorm_app;
GRANT INSERT ON olay_kutu TO mdorm_app;
