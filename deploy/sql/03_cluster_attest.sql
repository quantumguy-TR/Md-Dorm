-- Yalnız seçilen hedef veritabanı. mdorm_bootstrap çalıştırır.
-- public şeması pg_database_owner olduğu için tanık orada durmaz.
-- Rol, üyelik veya genel ayar okuma yetkisi eklemez. Yolu döndürmez.
DROP FUNCTION IF EXISTS public.mdorm_attest_cluster(text);
DROP SCHEMA IF EXISTS mdorm_guard CASCADE;
CREATE SCHEMA mdorm_guard AUTHORIZATION mdorm_bootstrap;
REVOKE ALL ON SCHEMA mdorm_guard FROM PUBLIC;
GRANT USAGE ON SCHEMA mdorm_guard TO mdorm_owner;
CREATE FUNCTION mdorm_guard.mdorm_attest_cluster(expected_dir text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog
AS $mdorm$
SELECT lower(rtrim(replace(current_setting('data_directory'), '/', chr(92)), chr(92))) = lower(rtrim(replace(expected_dir, '/', chr(92)), chr(92)))
$mdorm$;
REVOKE ALL ON FUNCTION mdorm_guard.mdorm_attest_cluster(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION mdorm_guard.mdorm_attest_cluster(text) FROM mdorm_app;
GRANT EXECUTE ON FUNCTION mdorm_guard.mdorm_attest_cluster(text) TO mdorm_owner;
