-- 0.1.147. Hesap açma oturum denetim izine düşer; açılan hesabın adı ayrı sütunda durur. 0001-0067 durur.

ALTER TABLE login_audit ADD COLUMN IF NOT EXISTS hedef text;
ALTER TABLE login_audit DROP CONSTRAINT IF EXISTS login_audit_action_check;
ALTER TABLE login_audit ADD CONSTRAINT login_audit_action_check
  CHECK (action IN ('GIRIS', 'CIKIS', 'BASARISIZ', 'KILIT', 'SIFRE', 'YETKI', 'KAPSAM', 'HESAP'));
