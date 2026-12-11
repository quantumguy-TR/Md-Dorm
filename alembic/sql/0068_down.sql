-- Denetim satırı silinmez; HESAP satırları kaldığı için eski kısıt doğrulanmadan geri konur.
ALTER TABLE login_audit DROP CONSTRAINT IF EXISTS login_audit_action_check;
ALTER TABLE login_audit ADD CONSTRAINT login_audit_action_check
  CHECK (action IN ('GIRIS', 'CIKIS', 'BASARISIZ', 'KILIT', 'SIFRE', 'YETKI', 'KAPSAM')) NOT VALID;
ALTER TABLE login_audit DROP COLUMN IF EXISTS hedef;
