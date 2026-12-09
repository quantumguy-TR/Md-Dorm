ALTER TABLE apivom_evidence ADD COLUMN clm_public jsonb;

REVOKE UPDATE, DELETE, TRUNCATE ON apivom_evidence, apivom_gazette FROM mdorm_app;
