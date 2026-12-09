DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;
DROP INDEX IF EXISTS oznitelik_ad_norm_yayin;
DROP INDEX IF EXISTS oznitelik_ad_norm_acik;
ALTER TABLE oznitelik_tanimi DROP COLUMN IF EXISTS ad_norm;

CREATE OR REPLACE FUNCTION mdorm_oznitelik_yayin_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.durum = 'YAYIN' THEN
    RAISE EXCEPTION 'yayinlanan oznitelik degismez' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER oznitelik_yayin_kilit
  BEFORE UPDATE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_oznitelik_yayin_kilit();
