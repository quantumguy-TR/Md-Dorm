-- 0064. Referans değeri iş birimi teyidini taşır (09.12.2026 kararı).
-- Teyitsiz değer listede görünür ama katalog denetiminde kesin değer sayılmaz.
-- Mevcut satırlar yetkili rolün elle girdiği değerlerdir; teyitli kabul edilir.

ALTER TABLE configurable_value ADD COLUMN IF NOT EXISTS teyit boolean NOT NULL DEFAULT true;
