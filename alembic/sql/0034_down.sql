DO $$
BEGIN
  IF to_regclass('public.altin_aday') IS NOT NULL AND (SELECT count(*) FROM altin_aday) > 0 THEN
    RAISE EXCEPTION '0034 geri alma kuyruk dolu. Once kuyrugu kapatin.';
  END IF;
END $$;

DROP FUNCTION IF EXISTS mdorm_altin_oneri(text, text, text, text, timestamptz);
DROP FUNCTION IF EXISTS mdorm_altin_onay(text, text, timestamptz, text, text, text, text, text);
DROP FUNCTION IF EXISTS mdorm_oznitelik_karar_ekle(text, text, text, text, timestamptz);
DROP TRIGGER IF EXISTS oznitelik_karar_kilit ON oznitelik_karar_kaydi;
DROP FUNCTION IF EXISTS mdorm_oznitelik_karar_kilit();
DROP TRIGGER IF EXISTS altin_aday_acilis ON altin_aday;
DROP FUNCTION IF EXISTS mdorm_altin_aday_acilis();

CREATE OR REPLACE FUNCTION mdorm_altin_karar_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN
    RAISE EXCEPTION 'karar satiri degismez' USING ERRCODE = '42501';
  END IF;
  IF NEW.karar = 'ONAY' AND NOT EXISTS (
    SELECT 1 FROM altin_aday_karar
    WHERE aday_id = NEW.aday_id AND karar = 'ONERI' AND karar_veren <> NEW.karar_veren
  ) THEN
    RAISE EXCEPTION 'onay satiri onerensiz' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION mdorm_altin_aday_sonuc() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.sonuc <> 'BEKLIYOR' AND NEW.sonuc IS DISTINCT FROM OLD.sonuc THEN
    RAISE EXCEPTION 'altin aday karari degismez' USING ERRCODE = '42501';
  END IF;
  IF TG_OP = 'UPDATE' AND NEW.sonuc IS DISTINCT FROM OLD.sonuc AND NEW.sonuc IN ('YENI', 'BAGLANDI', 'RED') THEN
    IF NEW.karar_veren IS NULL OR NEW.oneren IS NULL OR NEW.karar_veren = NEW.oneren THEN
      RAISE EXCEPTION 'altin aday dort goz ister' USING ERRCODE = '42501';
    END IF;
    IF NOT EXISTS (
      SELECT 1 FROM altin_aday_karar
      WHERE aday_id = NEW.id AND karar = 'ONAY' AND karar_veren = NEW.karar_veren
        AND karar_veren IS DISTINCT FROM NEW.oneren AND yontem = NEW.oneri_yontem
    ) THEN
      RAISE EXCEPTION 'altin aday onay kaydi yok' USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END $$;

DROP INDEX IF EXISTS altin_aday_idem_acik;
DROP INDEX IF EXISTS altin_aday_karar_oneri;
CREATE UNIQUE INDEX IF NOT EXISTS altin_aday_idem ON altin_aday (idem_anahtar);

GRANT SELECT, INSERT, UPDATE ON altin_aday TO mdorm_app;
GRANT SELECT, INSERT ON altin_aday_karar TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON altin_aday_karar FROM mdorm_app;
GRANT SELECT, INSERT ON oznitelik_karar_kaydi TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON oznitelik_karar_kaydi FROM mdorm_app;
