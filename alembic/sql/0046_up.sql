-- Kimlik ürünün içinden yazılır. Onaylayan imzalı oturumdan gelir.
-- Sözleşme kartı ve CLM onay kaydı olmadan aktiflik yazılmaz.
-- Sahip sessiz değişmez. Süper kullanıcı çalıştırırsa sahip mdorm_owner olur.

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
    'VERI_SORUMLUSU', 'ANA_VERI_BIRIMI', 'IC_DENETIM', 'BT_YONETICISI', 'VERI_YONETIMI', 'KVKK_SORUMLUSU'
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

CREATE OR REPLACE FUNCTION mdorm_yasam_iz(
  p_party text, p_onceki text, p_yeni text, p_aktor text, p_pozisyon text, p_neden text, p_kaynak text, p_zaman timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  kim text := md5(p_party || p_yeni || clock_timestamp()::text);
  tip text;
BEGIN
  INSERT INTO public.altin_yasam_iz (id, party_id, onceki, yeni, aktor, pozisyon, neden, kaynak, zaman)
  VALUES (kim, p_party, COALESCE(p_onceki, 'yok'), p_yeni, p_aktor, p_pozisyon, p_neden, p_kaynak, p_zaman);
  tip := CASE p_yeni
    WHEN 'aktif' THEN 'com.koyuncu.mdorm.taraf.aktiflesti'
    WHEN 'askida' THEN 'com.koyuncu.mdorm.taraf.askiya_alindi'
    ELSE 'com.koyuncu.mdorm.taraf.guncellendi'
  END;
  INSERT INTO public.olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (
    kim, tip, 'party:' || p_party,
    jsonb_build_object('party_id', p_party, 'durum', p_yeni),
    'BEKLIYOR', 0, p_zaman, p_zaman
  );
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

CREATE OR REPLACE FUNCTION mdorm_sozlesme_bagla(
  p_mdorm text, p_contract text, p_org text, p_aday text, p_zaman timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (
    SELECT 1
    FROM public.altin_aday a
    JOIN public.altin_aday_karar k ON k.aday_id = a.id AND k.karar = 'ONAY'
    WHERE a.id = p_aday
      AND a.contract_id = p_contract
      AND a.organization_id = p_org
      AND k.karar_veren = v_actor
  ) THEN
    RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.altin_sozlesme (mdorm_id, contract_id, organization_id, aday_id, olusturma)
  VALUES (p_mdorm, p_contract, p_org, p_aday, p_zaman)
  ON CONFLICT (mdorm_id, contract_id, organization_id) DO NOTHING;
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

CREATE OR REPLACE FUNCTION mdorm_dayanak_oner(p_id text, p_metin text, p_zaman timestamptz)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
  IF v_actor IS NULL OR NOT public.mdorm_rol_var(v_roller, 'KVKK_SORUMLUSU') THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_metin IS NULL OR length(btrim(p_metin)) < 8 THEN
    RAISE EXCEPTION 'dayanak onayci' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.izleme_kvkk_dayanak (id, metin, gecerli, kaydeden, kayit, oneren, onaylayan, durum)
  VALUES (p_id, btrim(p_metin), false, v_actor, p_zaman, v_actor, NULL, 'ONAY_BEKLIYOR');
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

CREATE OR REPLACE FUNCTION mdorm_parti_onay_yaz(
  p_party text, p_title text, p_norm text, p_country text, p_sinif text,
  p_firma text[], p_sektor text[], p_not text, p_version integer, p_bas date, p_son date, p_zaman timestamptz
) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_pozisyon text;
  v_yasam text;
  v_status text;
BEGIN
  SELECT actor, pozisyon INTO v_actor, v_pozisyon FROM public.mdorm_actor();
  IF v_actor IS NULL THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT durum INTO v_yasam FROM public.altin_yasam WHERE party_id = p_party;
  IF v_yasam IN ('askida', 'pasif') THEN
    v_status := NULL;
  ELSE
    v_status := 'AKTIF';
  END IF;
  UPDATE public.party
  SET title_raw = p_title,
      title_norm = p_norm,
      country = p_country,
      data_class = p_sinif,
      scope_firma = p_firma,
      scope_sektor = p_sektor,
      scope_note = p_not,
      version = p_version,
      valid_from = p_bas,
      valid_to = p_son,
      status = COALESCE(v_status, status),
      approved_by = v_actor,
      approved_by_position = v_pozisyon,
      recorded_at = p_zaman
  WHERE id = p_party;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_party_onayci_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_app'
     AND (NEW.approved_by IS DISTINCT FROM OLD.approved_by
          OR NEW.approved_by_position IS DISTINCT FROM OLD.approved_by_position) THEN
    RAISE EXCEPTION 'onayci kilit' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DO $sahip$
DECLARE
  fn text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_owner') THEN
    RAISE EXCEPTION 'mdorm_owner yok';
  END IF;
  FOREACH fn IN ARRAY ARRAY[
    'mdorm_yasam_sira(text)',
    'mdorm_kimlik_isle()',
    'mdorm_kullanici_ac(text,text,text,text,text,boolean)',
    'mdorm_yasam_iz(text,text,text,text,text,text,text,timestamptz)',
    'mdorm_party_yasam_esle()',
    'mdorm_yasam_gec(text,text,text,text,text,text,text,timestamptz)',
    'mdorm_sozlesme_bagla(text,text,text,text,timestamptz)',
    'mdorm_istisna_yayinla(text,integer,text)',
    'mdorm_dayanak_oner(text,text,timestamptz)',
    'mdorm_dayanak_yayinla(text,text)',
    'mdorm_parti_onay_yaz(text,text,text,text,text,text[],text[],text,integer,date,date,timestamptz)',
    'mdorm_party_onayci_kilit()'
  ]
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', fn);
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_yasam') THEN
    IF EXISTS (
      SELECT 1 FROM pg_proc p
      JOIN pg_roles r ON r.oid = p.proowner
      WHERE r.rolname = 'mdorm_yasam'
    ) THEN
      RAISE EXCEPTION 'mdorm_yasam hala sahip';
    END IF;
    DROP ROLE mdorm_yasam;
  END IF;
END
$sahip$;

REVOKE ALL ON FUNCTION mdorm_kimlik_isle() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_kullanici_ac(text, text, text, text, text, boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_yasam_iz(text, text, text, text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_party_yasam_esle() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_istisna_yayinla(text, integer, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_dayanak_oner(text, text, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_dayanak_yayinla(text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_parti_onay_yaz(text, text, text, text, text, text[], text[], text, integer, date, date, timestamptz) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_party_onayci_kilit() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_yasam_sira(text) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION mdorm_kimlik_isle() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kullanici_ac(text, text, text, text, text, boolean) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_party_yasam_esle() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_yasam_gec(text, text, text, text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_istisna_yayinla(text, integer, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_dayanak_oner(text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_dayanak_yayinla(text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_parti_onay_yaz(text, text, text, text, text, text[], text[], text, integer, date, date, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_party_onayci_kilit() TO mdorm_app;

REVOKE INSERT ON app_user FROM mdorm_app;
REVOKE INSERT, UPDATE, DELETE ON izleme_kvkk_dayanak FROM mdorm_app;
GRANT UPDATE (approved_by, approved_by_position) ON party TO mdorm_app;
