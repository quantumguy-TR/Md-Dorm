DO $$
DECLARE
  cift integer;
BEGIN
  SELECT count(*) INTO cift FROM (
    SELECT alan_karti_id, ad_norm
    FROM oznitelik_tanimi
    WHERE durum = 'YAYIN'
    GROUP BY alan_karti_id, ad_norm
    HAVING count(*) > 1
  ) mukerrer;
  IF cift > 0 THEN
    RAISE EXCEPTION '0032 durdu: ayni alanda ayni adin birden fazla yayin satiri var. Sema 0031 de kalir. Cift yayinlari kapatin.';
  END IF;
END $$;

DROP INDEX IF EXISTS oznitelik_ad_norm_yayin;
DROP INDEX IF EXISTS oznitelik_ad_norm_acik;
ALTER TABLE oznitelik_tanimi DROP COLUMN IF EXISTS ad_norm;
ALTER TABLE oznitelik_tanimi ADD COLUMN ad_norm text
  GENERATED ALWAYS AS (btrim(regexp_replace(lower(ad), '[[:space:]]+', ' ', 'g'))) STORED;

CREATE UNIQUE INDEX oznitelik_ad_norm_surum
  ON oznitelik_tanimi (alan_karti_id, ad_norm, surum);

CREATE UNIQUE INDEX oznitelik_ad_norm_acik
  ON oznitelik_tanimi (alan_karti_id, ad_norm)
  WHERE durum = 'ONAY_BEKLIYOR';

CREATE TABLE oznitelik_karar_kaydi (
  id text PRIMARY KEY,
  oznitelik_id text NOT NULL,
  karar text NOT NULL CHECK (karar IN ('ONAY', 'RED')),
  karar_veren text NOT NULL,
  karar_zamani timestamptz NOT NULL
);

CREATE TRIGGER oznitelik_karar_no_delete BEFORE DELETE ON oznitelik_karar_kaydi
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER oznitelik_karar_no_truncate BEFORE TRUNCATE ON oznitelik_karar_kaydi
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_katalog_truncate_guard();

GRANT SELECT, INSERT ON oznitelik_karar_kaydi TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON oznitelik_karar_kaydi FROM mdorm_app;

CREATE OR REPLACE FUNCTION mdorm_oznitelik_yayin_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.durum = 'YAYIN' THEN
      IF NEW.kaynak = 'belge' AND NEW.talep_eden = 'belge' THEN
        IF current_user = 'mdorm_app' THEN
          RAISE EXCEPTION 'belge satiri uygulama roluyle eklenemez' USING ERRCODE = '42501';
        END IF;
        RETURN NEW;
      END IF;
      RAISE EXCEPTION 'yayin satiri dogrudan eklenemez' USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
  END IF;
  IF OLD.durum = 'YAYIN' THEN
    RAISE EXCEPTION 'yayinlanan oznitelik degismez' USING ERRCODE = '42501';
  END IF;
  IF NEW.durum = 'YAYIN' THEN
    IF NEW.yayinlayan IS NULL OR NEW.yayinlayan = OLD.talep_eden THEN
      RAISE EXCEPTION 'yayin dort goz ister' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM oznitelik_karar_kaydi
      WHERE oznitelik_id = NEW.id
        AND karar = 'ONAY'
        AND karar_veren = NEW.yayinlayan
        AND karar_veren IS DISTINCT FROM OLD.talep_eden
    ) THEN
      RAISE EXCEPTION 'yayin onay kaydi yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END $$;
