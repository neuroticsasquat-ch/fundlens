-- check: schema
-- debt's key (cycle, source, source_record_id) is never null and never repeated (NEU-3155): the id
-- is made from the debt's committee, creditor and purpose, so two rows with one id are one debt
-- counted twice.
SELECT cycle, source, source_record_id, count(*) AS copies
FROM debt
GROUP BY cycle, source, source_record_id
HAVING source_record_id IS NULL OR count(*) > 1;
