ALTER TABLE contract_card DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE contract_card DROP COLUMN IF EXISTS approved_by;
ALTER TABLE contract_card DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE contract_card DROP COLUMN IF EXISTS requested_by;
ALTER TABLE contract_card DROP COLUMN IF EXISTS recorded_at;

DROP TRIGGER IF EXISTS party_role_fill_id ON party_role;
DROP FUNCTION IF EXISTS mdorm_party_role_id();

ALTER TABLE party_role DROP CONSTRAINT IF EXISTS party_role_id_key;
ALTER TABLE party_role DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE party_role DROP COLUMN IF EXISTS approved_by;
ALTER TABLE party_role DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE party_role DROP COLUMN IF EXISTS requested_by;
ALTER TABLE party_role DROP COLUMN IF EXISTS recorded_at;
ALTER TABLE party_role DROP COLUMN IF EXISTS version;
ALTER TABLE party_role DROP COLUMN IF EXISTS status;
ALTER TABLE party_role DROP COLUMN IF EXISTS id;

ALTER TABLE location DROP COLUMN IF EXISTS approved_by_position;
ALTER TABLE location DROP COLUMN IF EXISTS approved_by;
ALTER TABLE location DROP COLUMN IF EXISTS requested_by_position;
ALTER TABLE location DROP COLUMN IF EXISTS requested_by;
ALTER TABLE location DROP COLUMN IF EXISTS recorded_at;
ALTER TABLE location DROP COLUMN IF EXISTS version;
