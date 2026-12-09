ALTER TABLE representation_authority DROP CONSTRAINT IF EXISTS representation_unlimited_limit;
ALTER TABLE representation_authority DROP COLUMN IF EXISTS unlimited;
