UPDATE customer_pack_spec SET status = 'AKTIF' WHERE status IN ('ONAYLI', 'TASLAK');
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS approved_by;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS requested_by;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS recorded_at;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS version;
ALTER TABLE customer_pack_spec DROP COLUMN IF EXISTS status;

UPDATE org_unit SET status = 'AKTIF' WHERE status IN ('ONAYLI', 'TASLAK');
ALTER TABLE org_unit DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE org_unit DROP COLUMN IF EXISTS approved_by;
ALTER TABLE org_unit DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE org_unit DROP COLUMN IF EXISTS requested_by;

UPDATE sku SET status = 'AKTIF' WHERE status IN ('ONAYLI', 'TASLAK');
ALTER TABLE sku DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE sku DROP COLUMN IF EXISTS approved_by;
ALTER TABLE sku DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE sku DROP COLUMN IF EXISTS requested_by;
ALTER TABLE sku DROP COLUMN IF EXISTS recorded_at;
ALTER TABLE sku DROP COLUMN IF EXISTS version;

UPDATE packaging SET status = 'AKTIF' WHERE status IN ('ONAYLI', 'TASLAK');
ALTER TABLE packaging DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE packaging DROP COLUMN IF EXISTS approved_by;
ALTER TABLE packaging DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE packaging DROP COLUMN IF EXISTS requested_by;
ALTER TABLE packaging DROP COLUMN IF EXISTS recorded_at;
ALTER TABLE packaging DROP COLUMN IF EXISTS version;

UPDATE product SET status = 'AKTIF' WHERE status IN ('ONAYLI', 'TASLAK');
ALTER TABLE product DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE product DROP COLUMN IF EXISTS approved_by;
ALTER TABLE product DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE product DROP COLUMN IF EXISTS requested_by;
