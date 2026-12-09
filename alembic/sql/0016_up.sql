-- Yaşam geçişi isteği. Durum, onay ayrı kişi tarafından verilene kadar değişmez.

ALTER TABLE product_lifecycle
  ADD COLUMN pending_life_state text,
  ADD COLUMN pending_requested_by text,
  ADD COLUMN pending_requested_by_position text;

ALTER TABLE product_lifecycle
  ADD CONSTRAINT product_lifecycle_pending_check
  CHECK (pending_life_state IS NULL OR pending_life_state IN ('TASLAK', 'AKTIF', 'DURDURULDU', 'ARSIV'));
