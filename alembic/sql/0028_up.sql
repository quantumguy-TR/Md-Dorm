DO $$
DECLARE
  tekrar integer;
BEGIN
  SELECT count(*) INTO tekrar FROM (
    SELECT payload->>'karar_id' AS karar
    FROM change_request
    WHERE entity_type = 'kural_oneri'
      AND status IN ('TASLAK', 'ONAY_BEKLIYOR', 'ONAYLANDI')
      AND coalesce(payload->>'karar_id', '') <> ''
    GROUP BY payload->>'karar_id'
    HAVING count(*) > 1
  ) mukerrer;
  IF tekrar > 0 THEN
    RAISE EXCEPTION '0028 durdu: acik kural onerisinde mukerrer karar kimligi var. Sema 0027 de kalir. Tekrarlayan onerileri kapatin.';
  END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS change_request_kural_karar_acik
  ON change_request ((payload->>'karar_id'))
  WHERE entity_type = 'kural_oneri'
    AND status IN ('TASLAK', 'ONAY_BEKLIYOR', 'ONAYLANDI');
