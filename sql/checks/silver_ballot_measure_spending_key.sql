-- check: state
-- ballot_measure_spending's key (cycle, source, source_record_id) is never null and never repeated
-- (NEU-3139).
SELECT cycle, source, source_record_id, count(*) AS copies
FROM ballot_measure_spending
GROUP BY cycle, source, source_record_id
HAVING source_record_id IS NULL OR count(*) > 1;
