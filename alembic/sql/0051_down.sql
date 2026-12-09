-- 0.1.125 iniş. 0050 kart kuralı durur. İki tetiğin PUBLIC icrası 0050 hâline döner.

DROP TRIGGER IF EXISTS mdorm_grup_ici_kilit ON party;
DROP FUNCTION IF EXISTS mdorm_grup_ici_kilit();
DROP FUNCTION IF EXISTS mdorm_kart_aday_bagla(text, text, text);
DROP FUNCTION IF EXISTS mdorm_grup_onay(text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_grup_oner(text, text, text, boolean, timestamptz);
DROP FUNCTION IF EXISTS mdorm_grup_esle_hepsi();
DROP FUNCTION IF EXISTS mdorm_grup_ici_esle(text);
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

DROP INDEX IF EXISTS altin_sozlesme_tek_bag;
DROP TABLE IF EXISTS grup_sirket;
ALTER TABLE contract_card DROP COLUMN IF EXISTS aktivasyon_aday_id;

DO $acl_geri$
DECLARE
  r record;
  n integer;
  tur integer;
BEGIN
  IF to_regclass('public.mdorm_acl_kopya') IS NULL THEN
    RETURN;
  END IF;
  EXECUTE 'ALTER DEFAULT PRIVILEGES FOR ROLE mdorm_owner GRANT EXECUTE ON FUNCTIONS TO PUBLIC';
  CREATE TEMP TABLE mdorm_tetik_kopya (
    tanim text NOT NULL
  ) ON COMMIT DROP;
  INSERT INTO mdorm_tetik_kopya (tanim)
  SELECT pg_get_triggerdef(t.oid)
  FROM pg_trigger t
  JOIN mdorm_acl_kopya k ON k.fn = t.tgfoid
  WHERE NOT t.tgisinternal AND k.acl_yok
    AND NOT EXISTS (SELECT 1 FROM pg_inherits i WHERE i.inhrelid = t.tgrelid);
  FOR r IN
    SELECT t.tgname, t.tgrelid::regclass AS tablo
    FROM pg_trigger t
    JOIN mdorm_acl_kopya k ON k.fn = t.tgfoid
    WHERE NOT t.tgisinternal AND k.acl_yok
      AND NOT EXISTS (SELECT 1 FROM pg_inherits i WHERE i.inhrelid = t.tgrelid)
  LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS %I ON %s', r.tgname, r.tablo);
  END LOOP;
  FOR tur IN 1..30 LOOP
    IF NOT EXISTS (
      SELECT 1 FROM mdorm_acl_kopya k
      WHERE k.acl_yok AND to_regprocedure(k.imza) IS NOT NULL
    ) THEN
      EXIT;
    END IF;
    n := 0;
    FOR r IN SELECT imza FROM mdorm_acl_kopya WHERE acl_yok AND to_regprocedure(imza) IS NOT NULL LOOP
      BEGIN
        EXECUTE format('DROP FUNCTION %s', r.imza);
        n := n + 1;
      EXCEPTION
        WHEN dependent_objects_still_exist THEN
          NULL;
      END;
    END LOOP;
    IF n = 0 THEN
      RAISE EXCEPTION 'acl iniş durdu';
    END IF;
  END LOOP;
  FOR r IN SELECT imza, tanim FROM mdorm_acl_kopya WHERE acl_yok LOOP
    IF to_regprocedure(r.imza) IS NULL THEN
      EXECUTE r.tanim;
      IF current_user IS DISTINCT FROM 'mdorm_owner' THEN
        EXECUTE format('ALTER FUNCTION %s OWNER TO mdorm_owner', r.imza);
      END IF;
    END IF;
  END LOOP;
  FOR r IN SELECT tanim FROM mdorm_tetik_kopya LOOP
    BEGIN
      EXECUTE r.tanim;
    EXCEPTION
      WHEN duplicate_object THEN
        NULL;
    END;
  END LOOP;
  EXECUTE 'ALTER DEFAULT PRIVILEGES FOR ROLE mdorm_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC';
  DROP TABLE public.mdorm_acl_kopya;
END
$acl_geri$;
