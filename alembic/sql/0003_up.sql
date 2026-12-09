-- Kural yürürlüğü salt eklemeli etki kaydıdır. Yayın satırı güncellenmez.
ALTER TABLE approval_task ADD COLUMN requested_by text;

CREATE TABLE rule_effect (
  seq bigint PRIMARY KEY,
  rule_id text NOT NULL,
  version integer NOT NULL,
  effect text NOT NULL CHECK (effect IN ('YAYIN', 'GERI_AL', 'EMEKLI')),
  at timestamptz NOT NULL,
  actor_subject text NOT NULL,
  actor_position_code text NOT NULL,
  approver_subject text NOT NULL,
  approver_position_code text NOT NULL,
  note text NOT NULL
);

CREATE INDEX rule_effect_rule ON rule_effect (rule_id, seq DESC);

CREATE TRIGGER rule_effect_no_update BEFORE UPDATE OR DELETE ON rule_effect
  FOR EACH ROW EXECUTE FUNCTION mdorm_reject_mutation();
CREATE TRIGGER rule_effect_no_truncate BEFORE TRUNCATE ON rule_effect
  FOR EACH STATEMENT EXECUTE FUNCTION mdorm_reject_mutation();
