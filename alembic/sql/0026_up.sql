CREATE TABLE IF NOT EXISTS apivom_budget_hold (
  id text PRIMARY KEY,
  day date NOT NULL,
  amount_usd numeric(12, 4) NOT NULL,
  reserved_at timestamptz NOT NULL,
  state text NOT NULL DEFAULT 'ACIK',
  CHECK (state IN ('ACIK', 'DUSEN', 'HARCANAN'))
);

DROP TRIGGER IF EXISTS apivom_budget_hold_no_delete ON apivom_budget_hold;
DROP TRIGGER IF EXISTS apivom_budget_hold_no_truncate ON apivom_budget_hold;
CREATE TRIGGER apivom_budget_hold_no_delete BEFORE DELETE ON apivom_budget_hold FOR EACH ROW EXECUTE FUNCTION mdorm_business_delete_guard();
CREATE TRIGGER apivom_budget_hold_no_truncate BEFORE TRUNCATE ON apivom_budget_hold FOR EACH STATEMENT EXECUTE FUNCTION mdorm_business_delete_guard();

GRANT SELECT, INSERT, UPDATE ON apivom_budget_hold TO mdorm_app;
REVOKE DELETE, TRUNCATE ON apivom_budget_hold FROM mdorm_app;
