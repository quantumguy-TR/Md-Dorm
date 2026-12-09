-- 0.1.135. Nexus hazırlığı salt okunur ve maskeli. Ham kimlik yazılmaz.
-- 0001-0061 durur.

CREATE TABLE nexus_parti (
  id text PRIMARY KEY,
  durum text NOT NULL CHECK (durum IN ('HAZIRLIK', 'DOGRULANDI', 'INCELEME')),
  dosya_sayisi integer NOT NULL,
  satir_sayisi integer NOT NULL,
  hata_sayisi integer NOT NULL,
  olusturma timestamptz NOT NULL
);

CREATE TABLE nexus_satir (
  id text PRIMARY KEY,
  parti_id text NOT NULL REFERENCES nexus_parti (id),
  tur text NOT NULL,
  durum text NOT NULL CHECK (durum IN ('aday', 'dogrulanmamis_aday', 'inceleme_bekliyor')),
  gorunen text NOT NULL,
  belirtec text NOT NULL,
  saglama text NOT NULL CHECK (saglama IN ('gecerli', 'gecersiz', 'yok')),
  ebeveyn_id text,
  mdorm_dogum text,
  alanlar jsonb NOT NULL
);

CREATE TABLE nexus_soy (
  id text PRIMARY KEY,
  parti_id text NOT NULL,
  dogum text NOT NULL,
  xmin_kayit text NOT NULL,
  ctid_kayit text NOT NULL
);

CREATE OR REPLACE FUNCTION mdorm_nexus_dogum_yaz() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_uid text;
BEGIN
  v_uid := gen_random_uuid()::text;
  UPDATE public.nexus_satir
     SET mdorm_dogum = v_uid
   WHERE ctid = NEW.ctid AND mdorm_dogum IS NULL;
  INSERT INTO public.nexus_soy (id, parti_id, dogum, xmin_kayit, ctid_kayit)
  SELECT t.id, t.parti_id, t.mdorm_dogum, t.xmin::text, t.ctid::text
    FROM public.nexus_satir t
   WHERE t.id = NEW.id
  ON CONFLICT (id) DO NOTHING;
  RETURN NULL;
END;
$$;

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
       AND s.xmin_kayit = OLD.xmin::text
       AND s.ctid_kayit = OLD.ctid::text
  ) THEN
    RETURN NULL;
  END IF;
  DELETE FROM public.nexus_soy WHERE id = OLD.id AND parti_id = OLD.parti_id;
  RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_nexus_dogum_yaz ON nexus_satir;
CREATE TRIGGER mdorm_nexus_dogum_yaz
  AFTER INSERT ON nexus_satir
  FOR EACH ROW EXECUTE FUNCTION mdorm_nexus_dogum_yaz();

DROP TRIGGER IF EXISTS mdorm_nexus_kimlik_kilit ON nexus_satir;
CREATE TRIGGER mdorm_nexus_kimlik_kilit
  BEFORE UPDATE ON nexus_satir
  FOR EACH ROW EXECUTE FUNCTION mdorm_nexus_kimlik_kilit();

DROP TRIGGER IF EXISTS mdorm_nexus_sil ON nexus_satir;
CREATE TRIGGER mdorm_nexus_sil
  BEFORE DELETE ON nexus_satir
  FOR EACH ROW EXECUTE FUNCTION mdorm_nexus_sil();

DROP TRIGGER IF EXISTS mdorm_nexus_sil_truncate ON nexus_satir;
CREATE TRIGGER mdorm_nexus_sil_truncate
  BEFORE TRUNCATE ON nexus_satir
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_nexus_sil();

CREATE OR REPLACE FUNCTION mdorm_nexus_birlestir_iste(p_sol text, p_sag text, p_actor text, p_belirtec text, p_konu text, p_gorev text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_parti text;
BEGIN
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
  VALUES (p_gorev, 'nexus_birlestirme', p_konu, 'ANA_VERI_BIRIMI', 'BEKLIYOR', clock_timestamp(), p_actor);
  RETURN p_gorev;
END;
$$;

CREATE OR REPLACE FUNCTION mdorm_nexus_birlestir_uygula(p_gorev text, p_actor text)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
  v_istek text;
  v_acan text;
  v_alan jsonb;
BEGIN
  SELECT subject_id, requested_by INTO v_istek, v_acan
    FROM public.approval_task
   WHERE id = p_gorev AND subject_type = 'nexus_birlestirme' AND status = 'BEKLIYOR';
  IF v_istek IS NULL THEN
    RAISE EXCEPTION 'gorev yok' USING ERRCODE = '42501';
  END IF;
  IF v_acan = p_actor THEN
    RAISE EXCEPTION 'dort goz' USING ERRCODE = '42501';
  END IF;
  SELECT alanlar INTO v_alan FROM public.nexus_satir WHERE id = v_istek;
  UPDATE public.nexus_satir
     SET durum = 'dogrulanmamis_aday'
   WHERE id IN (v_alan->>'sol', v_alan->>'sag')
     AND durum IS DISTINCT FROM 'aktif';
  IF EXISTS (SELECT 1 FROM public.nexus_satir WHERE id IN (v_alan->>'sol', v_alan->>'sag') AND durum = 'aktif') THEN
    RAISE EXCEPTION 'aktif inmez' USING ERRCODE = '42501';
  END IF;
  UPDATE public.approval_task
     SET status = 'ONAYLANDI', decision = 'ONAY', decided_by = p_actor, decided_at = clock_timestamp()
   WHERE id = p_gorev;
END;
$$;

REVOKE ALL ON nexus_parti, nexus_satir, nexus_soy FROM PUBLIC, mdorm_app;
GRANT SELECT ON nexus_parti, nexus_satir, nexus_soy TO mdorm_app;

REVOKE ALL ON FUNCTION mdorm_nexus_dogum_yaz() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_nexus_kimlik_kilit() FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_nexus_sil() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_nexus_dogum_yaz() TO mdorm_app, mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_nexus_kimlik_kilit() TO mdorm_app, mdorm_loader;
GRANT EXECUTE ON FUNCTION mdorm_nexus_sil() TO mdorm_app, mdorm_loader;
REVOKE ALL ON FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_nexus_birlestir_uygula(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text, text) TO mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_nexus_birlestir_uygula(text, text) TO mdorm_app;

DO $sahip$
BEGIN
  ALTER TABLE nexus_parti OWNER TO mdorm_owner;
  ALTER TABLE nexus_satir OWNER TO mdorm_owner;
  ALTER TABLE nexus_soy OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_dogum_yaz() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_kimlik_kilit() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_sil() OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_birlestir_iste(text, text, text, text, text, text) OWNER TO mdorm_owner;
  ALTER FUNCTION mdorm_nexus_birlestir_uygula(text, text) OWNER TO mdorm_owner;
END
$sahip$;
