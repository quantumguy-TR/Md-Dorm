DO $$
DECLARE
  kullanici integer;
BEGIN
  SELECT count(*) INTO kullanici FROM (
    SELECT 1 FROM oznitelik_tanimi WHERE kaynak IS DISTINCT FROM 'belge'
    UNION ALL
    SELECT 1 FROM oznitelik_deger
  ) AS satir;
  IF kullanici > 0 AND current_setting('mdorm.allow_destructive_downgrade', true) IS DISTINCT FROM 'on' THEN
    RAISE EXCEPTION '0029 geri alma kullanici ozniteligini dusurur. Yikici geri alma kapali.';
  END IF;
END $$;

DROP TRIGGER IF EXISTS katalog_bosluk_no_delete ON katalog_bosluk;
DROP TRIGGER IF EXISTS kci_kimlik_no_delete ON kci_kimlik;
DROP TRIGGER IF EXISTS olay_katalogu_no_delete ON olay_katalogu;
DROP TRIGGER IF EXISTS kural_ailesi_no_delete ON kural_ailesi;
DROP TRIGGER IF EXISTS oznitelik_deger_no_delete ON oznitelik_deger;
DROP TRIGGER IF EXISTS oznitelik_tanimi_no_delete ON oznitelik_tanimi;
DROP TRIGGER IF EXISTS alan_karti_no_delete ON alan_karti;
DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;
DROP FUNCTION IF EXISTS mdorm_oznitelik_yayin_kilit();
DROP TABLE IF EXISTS katalog_bosluk;
DROP TABLE IF EXISTS kci_kimlik;
DROP TABLE IF EXISTS olay_katalogu;
DROP TABLE IF EXISTS kural_ailesi;
DROP TABLE IF EXISTS oznitelik_deger;
DROP TABLE IF EXISTS oznitelik_tanimi;
DROP TABLE IF EXISTS alan_karti;
