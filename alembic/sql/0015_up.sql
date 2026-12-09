-- Dört göz sütunları. Eski satırlar yerinde kalır. Yeni tablo yoktur.

ALTER TABLE location
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;

ALTER TABLE party_role ADD COLUMN id text;
UPDATE party_role SET id = party_id || ':' || role_type WHERE id IS NULL;
ALTER TABLE party_role ALTER COLUMN id SET NOT NULL;
ALTER TABLE party_role ADD CONSTRAINT party_role_id_key UNIQUE (id);
ALTER TABLE party_role
  ADD COLUMN status text NOT NULL DEFAULT 'ONAYLI',
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;

CREATE OR REPLACE FUNCTION mdorm_party_role_id() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.id IS NULL OR btrim(NEW.id) = '' THEN
    NEW.id := NEW.party_id || ':' || NEW.role_type;
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER party_role_fill_id
  BEFORE INSERT ON party_role
  FOR EACH ROW EXECUTE FUNCTION mdorm_party_role_id();

ALTER TABLE contract_card
  ADD COLUMN recorded_at timestamptz,
  ADD COLUMN requested_by text,
  ADD COLUMN requested_by_position text,
  ADD COLUMN approved_by text,
  ADD COLUMN approved_by_position text;
