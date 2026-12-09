DO $$
BEGIN
  IF to_regclass('public.altin_aday') IS NOT NULL AND (SELECT count(*) FROM altin_aday) > 0 THEN
    RAISE EXCEPTION '0033 geri alma kuyruk dolu. Once kuyrugu kapatin.';
  END IF;
END $$;

DROP TRIGGER IF EXISTS altin_aday_sonuc ON altin_aday;
DROP TRIGGER IF EXISTS altin_karar_kilit ON altin_aday_karar;
DROP FUNCTION IF EXISTS mdorm_altin_aday_sonuc();
DROP FUNCTION IF EXISTS mdorm_altin_karar_kilit();
DROP TABLE IF EXISTS altin_sozlesme;
DROP TABLE IF EXISTS altin_aday_karar;
DROP TABLE IF EXISTS altin_aday;
