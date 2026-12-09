DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;

ALTER TABLE oznitelik_tanimi ADD COLUMN IF NOT EXISTS ad_norm text;

UPDATE oznitelik_tanimi
SET ad_norm = btrim(lower(regexp_replace(ad, '[[:space:]]+', ' ', 'g')))
WHERE ad_norm IS NULL;

ALTER TABLE oznitelik_tanimi ALTER COLUMN ad_norm SET NOT NULL;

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
    RAISE EXCEPTION '0031 durdu: ayni alanda ayni adin birden fazla yayin satiri var. Sema onceki surumde kalir. Cift yayinlari kapatin.';
  END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS oznitelik_ad_norm_yayin
  ON oznitelik_tanimi (alan_karti_id, ad_norm)
  WHERE durum = 'YAYIN';

CREATE UNIQUE INDEX IF NOT EXISTS oznitelik_ad_norm_acik
  ON oznitelik_tanimi (alan_karti_id, ad_norm)
  WHERE durum = 'ONAY_BEKLIYOR';

CREATE OR REPLACE FUNCTION mdorm_oznitelik_yayin_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.durum = 'YAYIN' AND (NEW.kaynak IS DISTINCT FROM 'belge' OR NEW.talep_eden IS DISTINCT FROM 'belge') THEN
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
      SELECT 1 FROM approval_task
      WHERE subject_type = 'oznitelik'
        AND subject_id = NEW.id
        AND status = 'ONAYLANDI'
        AND decided_by = NEW.yayinlayan
        AND decided_by IS DISTINCT FROM OLD.talep_eden
    ) THEN
      RAISE EXCEPTION 'yayin onay gorevi yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;
CREATE TRIGGER oznitelik_yayin_kilit
  BEFORE INSERT OR UPDATE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_oznitelik_yayin_kilit();
