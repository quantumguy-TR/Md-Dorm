ALTER TABLE oznitelik_tanimi DROP CONSTRAINT IF EXISTS oznitelik_tanimi_durum_check;
ALTER TABLE oznitelik_tanimi ADD CONSTRAINT oznitelik_tanimi_durum_check
  CHECK (durum IN ('ONAY_BEKLIYOR', 'YAYIN', 'IADE', 'REDDEDILDI'));

DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;

UPDATE alan_karti
SET ad = btrim(regexp_replace(replace(replace(ad, E'\r', ' '), E'\n', ' '), '[[:space:]]+', ' ', 'g'));

UPDATE oznitelik_tanimi
SET ad = btrim(regexp_replace(replace(replace(ad, E'\r', ' '), E'\n', ' '), '[[:space:]]+', ' ', 'g'))
WHERE kaynak = 'belge';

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

CREATE OR REPLACE FUNCTION mdorm_katalog_truncate_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('mdorm.allow_truncate', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION 'kayıt silinemez: %', TG_TABLE_NAME USING ERRCODE = '42501';
  END IF;
  RETURN NULL;
END $$;

CREATE TRIGGER oznitelik_deger_no_truncate BEFORE TRUNCATE ON oznitelik_deger
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_katalog_truncate_guard();
CREATE TRIGGER oznitelik_tanimi_no_truncate BEFORE TRUNCATE ON oznitelik_tanimi
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_katalog_truncate_guard();
CREATE TRIGGER alan_karti_no_truncate BEFORE TRUNCATE ON alan_karti
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_katalog_truncate_guard();

REVOKE UPDATE ON oznitelik_deger FROM mdorm_app;
