-- Ürün, ambalaj, SKU, organizasyon ve müşteri ambalajı dört göz sütunları.
-- Eski satırlar onaylı kabul edilir. Yeni tablo yoktur.

ALTER TABLE product
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
UPDATE product SET status = 'ONAYLI' WHERE status = 'AKTIF';
UPDATE product
   SET requested_by = 'gecis',
       requested_by_position = 'GECIS',
       approved_by = 'gecis',
       approved_by_position = 'GECIS'
 WHERE requested_by IS NULL;

ALTER TABLE packaging
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
UPDATE packaging SET status = 'ONAYLI' WHERE status = 'AKTIF';
UPDATE packaging
   SET recorded_at = COALESCE(recorded_at, TIMESTAMPTZ '2026-01-01T00:00:00Z'),
       requested_by = 'gecis',
       requested_by_position = 'GECIS',
       approved_by = 'gecis',
       approved_by_position = 'GECIS'
 WHERE requested_by IS NULL;

ALTER TABLE sku
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
UPDATE sku SET status = 'ONAYLI' WHERE status = 'AKTIF';
UPDATE sku
   SET recorded_at = COALESCE(recorded_at, TIMESTAMPTZ '2026-01-01T00:00:00Z'),
       requested_by = 'gecis',
       requested_by_position = 'GECIS',
       approved_by = 'gecis',
       approved_by_position = 'GECIS'
 WHERE requested_by IS NULL;

ALTER TABLE org_unit
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
UPDATE org_unit SET status = 'ONAYLI' WHERE status = 'AKTIF';
UPDATE org_unit
   SET requested_by = 'gecis',
       requested_by_position = 'GECIS',
       approved_by = 'gecis',
       approved_by_position = 'GECIS'
 WHERE requested_by IS NULL;

ALTER TABLE customer_pack_spec
  ADD COLUMN status text NOT NULL DEFAULT 'ONAYLI',
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
UPDATE customer_pack_spec
   SET recorded_at = COALESCE(recorded_at, TIMESTAMPTZ '2026-01-01T00:00:00Z'),
       requested_by = 'gecis',
       requested_by_position = 'GECIS',
       approved_by = 'gecis',
       approved_by_position = 'GECIS'
 WHERE requested_by IS NULL;
