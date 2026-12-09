-- 0.1.128 iniş. Silme koruması 0002 gövdesine döner. Sentetik bayrak kalkar.

DROP FUNCTION IF EXISTS mdorm_sentetik_satir(text, jsonb);

CREATE OR REPLACE FUNCTION mdorm_business_delete_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
    END IF;
    RETURN NULL;
  END IF;
  RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
END;
$$;
