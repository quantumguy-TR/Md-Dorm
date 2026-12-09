-- Giriş denetimine yetki olayı. DELETE yoktur.

ALTER TABLE login_audit DROP CONSTRAINT IF EXISTS login_audit_action_check;
ALTER TABLE login_audit ADD CONSTRAINT login_audit_action_check
  CHECK (action IN ('GIRIS', 'CIKIS', 'BASARISIZ', 'KILIT', 'SIFRE', 'YETKI'));
