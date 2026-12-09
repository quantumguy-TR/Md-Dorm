DROP TRIGGER IF EXISTS oznitelik_yayin_kilit ON oznitelik_tanimi;

UPDATE alan_karti
SET ad = E'Hukuk ve Legal Operasyonlar\n(Sözleşme Yönetimi)'
WHERE ad = 'Hukuk ve Legal Operasyonlar (Sözleşme Yönetimi)';

UPDATE oznitelik_tanimi
SET ad = E'Tüm Standartlar\n(ISO)'
WHERE ad = 'Tüm Standartlar (ISO)' AND kaynak = 'belge';

GRANT UPDATE ON oznitelik_deger TO mdorm_app;

UPDATE oznitelik_tanimi SET durum = 'IADE' WHERE durum = 'REDDEDILDI';
ALTER TABLE oznitelik_tanimi DROP CONSTRAINT IF EXISTS oznitelik_tanimi_durum_check;
ALTER TABLE oznitelik_tanimi ADD CONSTRAINT oznitelik_tanimi_durum_check
  CHECK (durum IN ('ONAY_BEKLIYOR', 'YAYIN', 'IADE'));

DROP TRIGGER IF EXISTS alan_karti_no_truncate ON alan_karti;
DROP TRIGGER IF EXISTS oznitelik_tanimi_no_truncate ON oznitelik_tanimi;
DROP TRIGGER IF EXISTS oznitelik_deger_no_truncate ON oznitelik_deger;
DROP FUNCTION IF EXISTS mdorm_katalog_truncate_guard();

CREATE OR REPLACE FUNCTION mdorm_oznitelik_yayin_kilit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.durum = 'YAYIN' AND (
    NEW.ad IS DISTINCT FROM OLD.ad
    OR NEW.tip IS DISTINCT FROM OLD.tip
    OR NEW.zorunluluk IS DISTINCT FROM OLD.zorunluluk
    OR NEW.dogrulama IS DISTINCT FROM OLD.dogrulama
    OR NEW.surum IS DISTINCT FROM OLD.surum
    OR NEW.alan_karti_id IS DISTINCT FROM OLD.alan_karti_id
  ) THEN
    RAISE EXCEPTION 'yayinlanan oznitelik degismez';
  END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER oznitelik_yayin_kilit
  BEFORE UPDATE ON oznitelik_tanimi
  FOR EACH ROW EXECUTE FUNCTION mdorm_oznitelik_yayin_kilit();
