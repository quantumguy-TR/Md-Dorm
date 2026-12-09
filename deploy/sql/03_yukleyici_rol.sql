-- Superuser adımı. mdorm_owner bu rolü açamaz.
-- Yükleyici NOLOGIN'dir. API süreci (mdorm_app) SET ROLE yapamaz.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mdorm_loader') THEN
    CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
END $$;

GRANT mdorm_app TO mdorm_loader;
GRANT mdorm_loader TO mdorm_owner;
