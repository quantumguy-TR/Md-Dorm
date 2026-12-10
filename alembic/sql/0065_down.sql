-- 0065 geri alınır. Kalite sorunu satırları eski durumuna döner.

ALTER TABLE nexus_parti DROP COLUMN IF EXISTS anahtar_surumu;

UPDATE nexus_satir SET durum = 'dogrulanmamis_aday' WHERE durum = 'kalite_sorunu';
ALTER TABLE nexus_satir DROP CONSTRAINT IF EXISTS nexus_satir_durum_check;
ALTER TABLE nexus_satir ADD CONSTRAINT nexus_satir_durum_check
  CHECK (durum IN ('aday', 'dogrulanmamis_aday', 'inceleme_bekliyor'));
