-- 0.1.126. Aktivasyon sütunu uygulama rolüne kapalıdır. 0001-0051 gövdesi bu dosyada yeniden yazılmaz.

ALTER TABLE party ADD COLUMN IF NOT EXISTS segment text;
ALTER TABLE party ADD COLUMN IF NOT EXISTS kredi_esik numeric;

CREATE TABLE IF NOT EXISTS olcum_kaydi (
  id text PRIMARY KEY,
  tur text NOT NULL,
  adet integer NOT NULL,
  ms integer NOT NULL,
  sentetik boolean NOT NULL,
  olusturma timestamptz NOT NULL
);
REVOKE ALL ON olcum_kaydi FROM PUBLIC;
GRANT SELECT, INSERT ON olcum_kaydi TO mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_aktivasyon_kilit() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
  IF current_user = 'mdorm_owner' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'UPDATE' AND (
    NEW.aktivasyon_party_id IS DISTINCT FROM OLD.aktivasyon_party_id
    OR NEW.aktivasyon_aday_id IS DISTINCT FROM OLD.aktivasyon_aday_id
  ) THEN
    RAISE EXCEPTION 'aktivasyon yazilamaz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS mdorm_aktivasyon_kilit ON contract_card;
CREATE TRIGGER mdorm_aktivasyon_kilit
  BEFORE UPDATE OF aktivasyon_party_id, aktivasyon_aday_id ON contract_card
  FOR EACH ROW EXECUTE FUNCTION mdorm_aktivasyon_kilit();

REVOKE ALL ON FUNCTION mdorm_aktivasyon_kilit() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mdorm_aktivasyon_kilit() TO mdorm_app;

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
      AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
  LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', r.imza);
  END LOOP;
  IF to_regclass('public.olcum_kaydi') IS NOT NULL
     AND pg_get_userbyid((SELECT relowner FROM pg_class WHERE oid = 'public.olcum_kaydi'::regclass)) IS DISTINCT FROM 'mdorm_owner' THEN
    ALTER TABLE public.olcum_kaydi OWNER TO mdorm_owner;
  END IF;
END
$sahip$;
