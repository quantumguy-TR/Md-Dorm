-- 0.1.136. Parti damgası xmin'e bağlı değildir. Aktör biletten okunur.

ALTER TABLE nexus_satir ADD COLUMN IF NOT EXISTS saglamalar jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE OR REPLACE FUNCTION mdorm_nexus_kimlik_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  eski jsonb := to_jsonb(OLD);
  yeni jsonb := to_jsonb(NEW);
  k text;
BEGIN
  IF nullif(eski->>'mdorm_dogum', '') IS NOT NULL THEN
    NEW.mdorm_dogum := OLD.mdorm_dogum;
    yeni := to_jsonb(NEW);
  END IF;
  IF (eski->>'durum') IS DISTINCT FROM (yeni->>'durum')
     AND current_setting('mdorm.nexus_durum', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'durum yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF current_user IN ('mdorm_owner', 'mdorm_loader', 'postgres') THEN
    RETURN NEW;
  END IF;
  FOREACH k IN ARRAY ARRAY['id', 'parti_id', 'belirtec', 'ebeveyn_id']
  LOOP
    IF (eski->>k) IS DISTINCT FROM (yeni->>k) THEN
      RAISE EXCEPTION 'kimlik yazilamaz' USING ERRCODE = '42501';
    END IF;
  END LOOP;
  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_nexus_sil() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: nexus' USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  IF current_setting('mdorm.nexus_geri_al', true) IS DISTINCT FROM OLD.parti_id THEN
    RAISE EXCEPTION 'kayıt silinemez: nexus' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (
    SELECT 1 FROM public.nexus_soy s
     WHERE s.id = OLD.id
       AND s.parti_id = OLD.parti_id
       AND s.dogum = OLD.mdorm_dogum
  ) THEN
    RETURN NULL;
  END IF;
  DELETE FROM public.nexus_soy WHERE id = OLD.id AND parti_id = OLD.parti_id;
  RETURN OLD;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_gorev_acan_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user IN ('mdorm_owner', 'mdorm_loader', 'postgres') THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' AND NEW.subject_type = 'nexus_birlestirme' THEN
    RAISE EXCEPTION 'gorev yazilamaz' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.requested_by IS DISTINCT FROM OLD.requested_by THEN
    RAISE EXCEPTION 'gorev yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_gorev_acan_kilit ON approval_task;
CREATE TRIGGER mdorm_gorev_acan_kilit
  BEFORE INSERT OR UPDATE ON approval_task
  FOR EACH ROW EXECUTE FUNCTION mdorm_gorev_acan_kilit();

DROP FUNCTION IF EXISTS mdorm_nexus_birlestir_uygula(text, text);
DROP FUNCTION IF EXISTS mdorm_nexus_birlestir_iste(text, text, text, text, text, text);

CREATE OR REPLACE FUNCTION mdorm_nexus_birlestir_iste(p_sol text, p_sag text, p_belirtec text, p_konu text, p_gorev text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_parti text;
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  IF p_sol = p_sag THEN
    RAISE EXCEPTION 'birlestirme yok' USING ERRCODE = '42501';
  END IF;
  SELECT parti_id INTO v_parti FROM public.nexus_satir WHERE id = p_sol;
  IF v_parti IS NULL THEN
    RAISE EXCEPTION 'aday yok' USING ERRCODE = '42501';
  END IF;
  IF EXISTS (SELECT 1 FROM public.nexus_satir WHERE id IN (p_sol, p_sag) AND durum = 'aktif') THEN
    RAISE EXCEPTION 'aktif inmez' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.nexus_satir (id, parti_id, tur, durum, gorunen, belirtec, saglama, ebeveyn_id, alanlar)
  VALUES (p_konu, v_parti, 'inceleme', 'inceleme_bekliyor', 'MASKE-BIRLESTIRME', p_belirtec, 'yok', p_sol,
          jsonb_build_object('sol', p_sol, 'sag', p_sag));
  INSERT INTO public.approval_task (id, subject_type, subject_id, required_role, status, created_at, requested_by)
  VALUES (p_gorev, 'nexus_birlestirme', p_konu, 'ANA_VERI_BIRIMI', 'BEKLIYOR', clock_timestamp(), v_actor);
  RETURN p_gorev;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_nexus_birlestir_uygula(p_gorev text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_istek text;
  v_acan text;
  v_alan jsonb;
  v_actor text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT subject_id, requested_by INTO v_istek, v_acan
    FROM public.approval_task
   WHERE id = p_gorev AND subject_type = 'nexus_birlestirme' AND status = 'BEKLIYOR';
  IF v_istek IS NULL THEN
    RAISE EXCEPTION 'gorev yok' USING ERRCODE = '42501';
  END IF;
  IF v_acan = v_actor THEN
    RAISE EXCEPTION 'dort goz' USING ERRCODE = '42501';
  END IF;
  SELECT alanlar INTO v_alan FROM public.nexus_satir WHERE id = v_istek;
  PERFORM set_config('mdorm.nexus_durum', 'on', true);
  UPDATE public.nexus_satir
     SET durum = 'dogrulanmamis_aday'
   WHERE id IN (v_alan->>'sol', v_alan->>'sag')
     AND durum IS DISTINCT FROM 'aktif';
  PERFORM set_config('mdorm.nexus_durum', 'off', true);
  IF EXISTS (SELECT 1 FROM public.nexus_satir WHERE id IN (v_alan->>'sol', v_alan->>'sag') AND durum = 'aktif') THEN
    RAISE EXCEPTION 'aktif inmez' USING ERRCODE = '42501';
  END IF;
  UPDATE public.approval_task
     SET status = 'ONAYLANDI', decision = 'ONAY', decided_by = v_actor, decided_at = clock_timestamp()
   WHERE id = p_gorev;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_nexus_birlestir_iade(p_gorev text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_actor text;
  v_acan text;
BEGIN
  SELECT actor INTO v_actor FROM public.mdorm_actor();
  IF v_actor IS NULL OR btrim(v_actor) = '' THEN
    RAISE EXCEPTION 'istek yok' USING ERRCODE = '42501';
  END IF;
  SELECT requested_by INTO v_acan
    FROM public.approval_task
   WHERE id = p_gorev AND subject_type = 'nexus_birlestirme' AND status = 'BEKLIYOR';
  IF v_acan IS NULL THEN
    RAISE EXCEPTION 'gorev yok' USING ERRCODE = '42501';
  END IF;
  IF v_acan = v_actor THEN
    RAISE EXCEPTION 'dort goz' USING ERRCODE = '42501';
  END IF;
  UPDATE public.approval_task
     SET status = 'IADE', decision = 'IADE', decided_by = v_actor, decided_at = clock_timestamp()
   WHERE id = p_gorev;
END;
$$;

REVOKE ALL ON FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_nexus_birlestir_uygula(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_nexus_birlestir_iade(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_nexus_birlestir_uygula(text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_nexus_birlestir_iade(text) TO mdorm_app;
REVOKE ALL ON FUNCTION mdorm_gorev_acan_kilit() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_gorev_acan_kilit() TO mdorm_app;

DO $sahip$
BEGIN
  ALTER FUNCTION mdorm_nexus_kimlik_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_sil() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_gorev_acan_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_birlestir_uygula(text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_birlestir_iade(text) OWNER TO mdorm_owner;
END
$sahip$;
