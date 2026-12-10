-- 0064 inişi. Teyit bilgisi kaybolur; değerler durur.

ALTER TABLE configurable_value DROP COLUMN IF EXISTS teyit;
