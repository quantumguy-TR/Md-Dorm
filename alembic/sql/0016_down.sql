ALTER TABLE product_lifecycle DROP CONSTRAINT IF EXISTS product_lifecycle_pending_check;
ALTER TABLE product_lifecycle DROP COLUMN IF EXISTS pending_requested_by_position;
ALTER TABLE product_lifecycle DROP COLUMN IF EXISTS pending_requested_by;
ALTER TABLE product_lifecycle DROP COLUMN IF EXISTS pending_life_state;
