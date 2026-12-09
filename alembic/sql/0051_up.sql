-- 0.1.125. YENI adayı kartta adlandırılır. Sevk edilmiş 0001-0050 durur.

ALTER TABLE contract_card ADD COLUMN IF NOT EXISTS aktivasyon_aday_id text;

CREATE TABLE IF NOT EXISTS grup_sirket (
  id text PRIMARY KEY,
  vkn_ozet char(64) NOT NULL,
  durum text NOT NULL CHECK (durum IN ('ONAY_BEKLIYOR', 'YAYINDA', 'KALDIR_BEKLIYOR', 'KALDIRILDI')),
  surum integer NOT NULL,
  oneren text NOT NULL,
  onaylayan text,
  gerekce text NOT NULL,
  olusturma timestamptz NOT NULL,
  guncelleme timestamptz NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS grup_sirket_ozet_acik
  ON grup_sirket (vkn_ozet)
  WHERE durum IN ('ONAY_BEKLIYOR', 'YAYINDA', 'KALDIR_BEKLIYOR');
REVOKE ALL ON grup_sirket FROM PUBLIC, mdorm_app;
GRANT SELECT ON grup_sirket TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_grup_ici_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_owner' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' AND NEW.grup_ici IS TRUE THEN
    RAISE EXCEPTION 'grup yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.grup_ici IS DISTINCT FROM OLD.grup_ici THEN
    RAISE EXCEPTION 'grup yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_grup_ici_kilit ON party;
CREATE TRIGGER mdorm_grup_ici_kilit
  BEFORE INSERT OR UPDATE OF grup_ici ON party
  FOR EACH ROW EXECUTE FUNCTION mdorm_grup_ici_kilit();

DELETE FROM altin_sozlesme a
USING altin_sozlesme b
WHERE a.ctid > b.ctid
  AND a.mdorm_id = b.mdorm_id
  AND a.contract_id = b.contract_id;
CREATE UNIQUE INDEX IF NOT EXISTS altin_sozlesme_tek_bag
  ON altin_sozlesme (mdorm_id, contract_id);

CREATE OR REPLACE FUNCTION mdorm_grup_ici_esle(p_party text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_ozet text;
  v_var boolean;
  v_eski boolean;
  v_surum integer;
BEGIN
  SELECT encode(digest(i.id_value, 'sha256'), 'hex') INTO v_ozet
  FROM public.party_identifier i
  WHERE i.party_id = p_party AND i.id_type = 'VKN' AND i.active
  ORDER BY i.id_value
  LIMIT 1;
  v_var := v_ozet IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.grup_sirket g
    WHERE g.vkn_ozet = v_ozet AND g.durum = 'YAYINDA'
  );
  SELECT grup_ici, version INTO v_eski, v_surum FROM public.party WHERE id = p_party;
  IF NOT FOUND THEN
    RETURN;
  END IF;
  IF NOT v_var AND v_eski IS NOT TRUE THEN
    RETURN;
  END IF;
  IF v_eski IS NOT DISTINCT FROM v_var THEN
    RETURN;
  END IF;
  UPDATE public.party SET grup_ici = v_var WHERE id = p_party;
  INSERT INTO public.entity_version (
    entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
    approved_by, approved_by_position, source, valid_from, recorded_at
  ) VALUES (
    'party', p_party, v_surum + 1,
    jsonb_build_object('grup_ici', v_var, 'vkn_ozet', v_ozet),
    jsonb_build_object('grup_ici', v_var),
    'grup sirket listesi', 'sistem', 'SISTEM', 'sistem', 'SISTEM', 'KULLANICI', CURRENT_DATE, clock_timestamp()
  );
  UPDATE public.party SET version = v_surum + 1 WHERE id = p_party;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_grup_oner(
  p_ozet text, p_oneren text, p_gerekce text, p_kaldir boolean, p_now timestamptz
) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_id text;
  v_durum text;
  v_surum integer;
BEGIN
  IF p_ozet IS NULL OR length(p_ozet) <> 64 OR p_gerekce IS NULL OR length(btrim(p_gerekce)) < 3 THEN
    RAISE EXCEPTION 'grup bicim' USING ERRCODE = '22023';
  END IF;
  SELECT id, durum, surum INTO v_id, v_durum, v_surum
  FROM public.grup_sirket
  WHERE vkn_ozet = p_ozet AND durum IN ('ONAY_BEKLIYOR', 'YAYINDA', 'KALDIR_BEKLIYOR');
  IF p_kaldir THEN
    IF v_id IS NULL OR v_durum <> 'YAYINDA' THEN
      RAISE EXCEPTION 'grup yok' USING ERRCODE = '23503';
    END IF;
    UPDATE public.grup_sirket
    SET durum = 'KALDIR_BEKLIYOR', surum = surum + 1, oneren = p_oneren, onaylayan = NULL,
        gerekce = btrim(p_gerekce), guncelleme = p_now
    WHERE id = v_id;
    RETURN v_id;
  END IF;
  IF v_id IS NOT NULL THEN
    RAISE EXCEPTION 'grup var' USING ERRCODE = '23505';
  END IF;
  v_id := md5(clock_timestamp()::text || p_ozet);
  INSERT INTO public.grup_sirket (id, vkn_ozet, durum, surum, oneren, onaylayan, gerekce, olusturma, guncelleme)
  VALUES (v_id, p_ozet, 'ONAY_BEKLIYOR', 1, p_oneren, NULL, btrim(p_gerekce), p_now, p_now);
  RETURN v_id;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_grup_onay(p_id text, p_onay text, p_poz text, p_now timestamptz) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_durum text;
  v_oneren text;
  v_ozet text;
  v_surum integer;
  v_gerekce text;
  v_yeni text;
BEGIN
  SELECT durum, oneren, vkn_ozet, surum, gerekce INTO v_durum, v_oneren, v_ozet, v_surum, v_gerekce
  FROM public.grup_sirket WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'grup yok' USING ERRCODE = '23503';
  END IF;
  IF v_oneren = p_onay THEN
    RAISE EXCEPTION 'grup dort goz' USING ERRCODE = '42501';
  END IF;
  IF v_durum = 'ONAY_BEKLIYOR' THEN
    v_yeni := 'YAYINDA';
  ELSIF v_durum = 'KALDIR_BEKLIYOR' THEN
    v_yeni := 'KALDIRILDI';
  ELSE
    RAISE EXCEPTION 'grup durum' USING ERRCODE = '23514';
  END IF;
  UPDATE public.grup_sirket
  SET durum = v_yeni, onaylayan = p_onay, guncelleme = p_now
  WHERE id = p_id;
  INSERT INTO public.entity_version (
    entity_type, entity_id, version, snapshot, diff, reason, changed_by, changed_by_position,
    approved_by, approved_by_position, source, valid_from, recorded_at
  ) VALUES (
    'grup_sirket', p_id, v_surum,
    jsonb_build_object('vkn_ozet', v_ozet, 'durum', v_yeni, 'surum', v_surum),
    NULL, v_gerekce, v_oneren, 'POZ', p_onay, p_poz, 'KULLANICI', CURRENT_DATE, p_now
  );
  PERFORM public.mdorm_grup_esle_hepsi();
  RETURN v_yeni;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_grup_esle_hepsi() RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  r record;
BEGIN
  FOR r IN SELECT id FROM public.party LOOP
    PERFORM public.mdorm_grup_ici_esle(r.id);
  END LOOP;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_kart_aday_bagla(p_kart text, p_aday text, p_party text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_n int;
BEGIN
  PERFORM 1 FROM public.contract_card WHERE id = p_kart FOR UPDATE;
  UPDATE public.contract_card
  SET aktivasyon_party_id = p_party,
      party_a = CASE WHEN party_a = p_aday THEN p_party ELSE party_a END,
      party_b = CASE WHEN party_b = p_aday THEN p_party ELSE party_b END
  WHERE id = p_kart
    AND aktivasyon_aday_id = p_aday
    AND (aktivasyon_party_id IS NULL OR aktivasyon_party_id = p_party)
    AND karsi_taraf_id IS DISTINCT FROM p_party
    AND approved_by IS NOT NULL
    AND status IS DISTINCT FROM 'TASLAK';
  GET DIAGNOSTICS v_n = ROW_COUNT;
  IF v_n <> 1 THEN
    RAISE EXCEPTION 'aktivasyon sozlesme' USING ERRCODE = '42501';
  END IF;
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
  SELECT p_mdorm, p_contract, p_org, p_aday, p_zaman
  WHERE NOT EXISTS (
    SELECT 1 FROM public.altin_sozlesme s
    WHERE s.mdorm_id = p_mdorm AND s.contract_id = p_contract
  )
  ON CONFLICT (mdorm_id, contract_id) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_koy(p_id text, p_tip text, p_konu text, p_govde jsonb, p_zaman timestamptz) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_party text;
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
  IF p_tip = 'com.koyuncu.mdorm.taraf.guncellendi' THEN
    v_party := p_govde->>'party_id';
    IF p_govde IS NULL OR jsonb_typeof(p_govde->'party_id') IS DISTINCT FROM 'string' OR btrim(COALESCE(v_party, '')) = '' THEN
      RAISE EXCEPTION 'olay govde' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.party WHERE id = v_party) THEN
      RAISE EXCEPTION 'olay govde' USING ERRCODE = '23503';
    END IF;
  END IF;
  INSERT INTO public.olay_kutu (id, tip, konu, govde, durum, deneme, sonraki, olusturma)
  VALUES (p_id, p_tip, p_konu, p_govde, 'BEKLIYOR', 0, p_zaman, p_zaman)
  ON CONFLICT (id) DO NOTHING;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_olay_durum(p_id text, p_durum text, p_deneme integer, p_sonraki timestamptz, p_hata text) RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_roller text;
  v_durum text;
  v_tip text;
  v_yeni text;
BEGIN
  SELECT actor, roller INTO v_actor, v_roller FROM public.mdorm_actor();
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
  IF v_yeni = 'OLU' THEN
    IF NOT public.mdorm_rol_var(v_roller, 'VERI_PLATFORMU') AND NOT public.mdorm_rol_var(v_roller, 'BT_YONETICISI') THEN
      RAISE EXCEPTION 'olay yetki' USING ERRCODE = '42501';
    END IF;
    IF p_hata IS NULL OR btrim(p_hata) = '' THEN
      RAISE EXCEPTION 'olay gerekce' USING ERRCODE = '42501';
    END IF;
  END IF;
  IF v_tip LIKE '%aktiflesti%' THEN
    IF NOT (
      (v_durum = 'BEKLIYOR' AND v_yeni = 'GONDERILDI')
      OR (v_durum = 'BEKLIYOR' AND v_yeni = 'BEKLIYOR')
      OR (v_durum = 'BEKLIYOR' AND v_yeni = 'OLU')
    ) THEN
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
  INSERT INTO public.olay_durum_iz (id, olay_id, onceki, yeni, aktor, zaman, gerekce)
  VALUES (
    md5(clock_timestamp()::text || p_id || v_actor || v_yeni),
    p_id, v_durum, v_yeni, v_actor, clock_timestamp(), NULLIF(btrim(COALESCE(p_hata, '')), '')
  );
END;
$$;

CREATE TABLE IF NOT EXISTS mdorm_acl_kopya (
  fn oid PRIMARY KEY,
  imza text NOT NULL,
  tanim text NOT NULL,
  acl_yok boolean NOT NULL
);
INSERT INTO mdorm_acl_kopya (fn, imza, tanim, acl_yok)
SELECT p.oid, p.oid::regprocedure::text, pg_get_functiondef(p.oid), p.proacl IS NULL
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'public'
  AND p.prokind = 'f'
  AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
  AND p.proname NOT IN (
    'mdorm_grup_ici_kilit', 'mdorm_grup_ici_esle', 'mdorm_grup_oner', 'mdorm_grup_onay',
    'mdorm_grup_esle_hepsi', 'mdorm_kart_aday_bagla'
  )
  AND (
    p.proacl IS NULL
    OR EXISTS (
      SELECT 1 FROM aclexplode(p.proacl) AS a
      WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
    )
  )
ON CONFLICT (fn) DO NOTHING;
REVOKE ALL ON mdorm_acl_kopya FROM PUBLIC, mdorm_app;

DO $public_kapat$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT p.oid::regprocedure AS imza
    FROM pg_proc p
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public'
      AND p.prokind = 'f'
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
      AND (
        p.proacl IS NULL
        OR EXISTS (
          SELECT 1 FROM aclexplode(p.proacl) AS a
          WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE'
        )
      )
  LOOP
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', r.imza);
  END LOOP;
  FOR r IN
    SELECT DISTINCT p.oid::regprocedure AS imza
    FROM pg_trigger t
    JOIN pg_proc p ON p.oid = t.tgfoid
    JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE n.nspname = 'public' AND NOT t.tgisinternal
  LOOP
    EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO mdorm_app', r.imza);
  END LOOP;
END
$public_kapat$;

GRANT EXECUTE ON FUNCTION mdorm_istisna_yayin() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_yasam_parti_esle() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_grup_ici_esle(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_grup_esle_hepsi() TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_grup_oner(text, text, text, boolean, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_grup_onay(text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_kart_aday_bagla(text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_sozlesme_bagla(text, text, text, text, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_koy(text, text, text, jsonb, timestamptz) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_olay_durum(text, text, integer, timestamptz, text) TO mdorm_app;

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
  IF to_regclass('public.grup_sirket') IS NOT NULL
     AND pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid = 'public.grup_sirket'::regclass)) IS DISTINCT FROM 'mdorm_owner' THEN
    ALTER TABLE public.grup_sirket OWNER TO mdorm_owner;
  END IF;
  IF to_regclass('public.mdorm_acl_kopya') IS NOT NULL
     AND pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid = 'public.mdorm_acl_kopya'::regclass)) IS DISTINCT FROM 'mdorm_owner' THEN
    ALTER TABLE public.mdorm_acl_kopya OWNER TO mdorm_owner;
  END IF;
END
$sahip$;

SELECT mdorm_grup_esle_hepsi();
