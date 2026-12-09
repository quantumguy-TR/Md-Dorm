ALTER TABLE apivom_budget_day ADD COLUMN IF NOT EXISTS reserved_usd numeric(12, 4) NOT NULL DEFAULT 0;
ALTER TABLE apivom_budget_day ADD COLUMN IF NOT EXISTS reserved_at timestamptz;
