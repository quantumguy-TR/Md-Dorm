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
    RAISE EXCEPTION '0032 geri alma cift yayin adini dar tekillige sigdiramaz. Cift surumleri kapatin.';
  END IF;
END $$;

DROP TRIGGER IF EXISTS oznitelik_karar_no_truncate ON oznitelik_karar_kaydi;
DROP TRIGGER IF EXISTS oznitelik_karar_no_delete ON oznitelik_karar_kaydi;
DROP TABLE IF EXISTS oznitelik_karar_kaydi;

DROP INDEX IF EXISTS oznitelik_ad_norm_surum;
DROP INDEX IF EXISTS oznitelik_ad_norm_acik;

CREATE UNIQUE INDEX oznitelik_ad_norm_yayin
  ON oznitelik_tanimi (alan_karti_id, ad_norm)
  WHERE durum = 'YAYIN';

CREATE UNIQUE INDEX oznitelik_ad_norm_acik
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
