-- Örnek parametre. Üretim kataloğuna değer yazılmaz.

CREATE TABLE example_parameter (
  code text PRIMARY KEY,
  value jsonb NOT NULL,
  note text NOT NULL,
  example boolean NOT NULL CHECK (example),
  created_by text NOT NULL,
  CHECK (code LIKE 'PRM-SENTETIK-%'),
  CHECK (code NOT IN ('PRM-MDM-02', 'PRM-PAY-04', 'PRM-MDM-04'))
);

CREATE TRIGGER example_parameter_no_delete BEFORE DELETE ON example_parameter
  FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT ON example_parameter TO mdorm_app;
REVOKE UPDATE, DELETE, TRUNCATE ON example_parameter FROM mdorm_app;
