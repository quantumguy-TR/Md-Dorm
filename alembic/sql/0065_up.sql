-- 0.1.145. Nexus kalite sorunu satırı ayrı durumla tutulur; parti aday anahtarı sürümünü taşır.
-- 0001-0064 durur.

ALTER TABLE nexus_satir DROP CONSTRAINT IF EXISTS nexus_satir_durum_check;
ALTER TABLE nexus_satir ADD CONSTRAINT nexus_satir_durum_check
  CHECK (durum IN ('aday', 'dogrulanmamis_aday', 'inceleme_bekliyor', 'kalite_sorunu'));

-- '0': gizli anahtar öncesi paket (anahtarsız özet). Mevcut partiler böyle kabul edilir.
ALTER TABLE nexus_parti ADD COLUMN IF NOT EXISTS anahtar_surumu text NOT NULL DEFAULT '0';
