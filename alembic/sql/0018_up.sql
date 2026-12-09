-- MDM yerel kullanıcı, oturum ve giriş denetimi. DELETE yoktur.

CREATE TABLE app_user (
  id text PRIMARY KEY,
  username text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  roles text[] NOT NULL,
  position_code text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  must_change_password boolean NOT NULL DEFAULT true,
  failed_count integer NOT NULL DEFAULT 0,
  locked_until timestamptz,
  created_at timestamptz NOT NULL,
  password_changed_at timestamptz
);

CREATE TABLE app_session (
  id text PRIMARY KEY,
  user_id text NOT NULL REFERENCES app_user (id),
  csrf text NOT NULL,
  created_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  revoked_at timestamptz
);

CREATE TABLE login_audit (
  id text PRIMARY KEY,
  username text NOT NULL,
  action text NOT NULL CHECK (action IN ('GIRIS', 'CIKIS', 'BASARISIZ', 'KILIT', 'SIFRE')),
  at timestamptz NOT NULL,
  ip text NOT NULL
);

CREATE TRIGGER app_user_no_delete BEFORE DELETE ON app_user FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER app_user_no_truncate BEFORE TRUNCATE ON app_user FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER app_session_no_delete BEFORE DELETE ON app_session FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER app_session_no_truncate BEFORE TRUNCATE ON app_session FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER login_audit_no_delete BEFORE DELETE ON login_audit FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER login_audit_no_truncate BEFORE TRUNCATE ON login_audit FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON app_user, app_session, login_audit TO mdorm_app;
REVOKE DELETE, TRUNCATE ON app_user, app_session, login_audit FROM mdorm_app;
