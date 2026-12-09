-- Kullanıcı kapsam çiftleri. Kaldırma pasifleştirmedir. DELETE yoktur.

CREATE TABLE app_user_scope (
  id text PRIMARY KEY,
  user_id text NOT NULL REFERENCES app_user (id),
  sektor text NOT NULL,
  firma text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL,
  retired_at timestamptz
);

CREATE TRIGGER app_user_scope_no_delete BEFORE DELETE ON app_user_scope FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER app_user_scope_no_truncate BEFORE TRUNCATE ON app_user_scope FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON app_user_scope TO mdorm_app;
REVOKE DELETE, TRUNCATE ON app_user_scope FROM mdorm_app;

ALTER TABLE login_audit DROP CONSTRAINT IF EXISTS login_audit_action_check;
ALTER TABLE login_audit ADD CONSTRAINT login_audit_action_check
  CHECK (action IN ('GIRIS', 'CIKIS', 'BASARISIZ', 'KILIT', 'SIFRE', 'YETKI', 'KAPSAM'));
