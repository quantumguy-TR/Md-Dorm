-- 0.1.145. Unvan benzerliğinde en yakın komşu sorgusu için GiST dizini. 0001-0065 durur.

CREATE INDEX IF NOT EXISTS party_title_trgm_gist ON party USING gist (title_norm gist_trgm_ops);
