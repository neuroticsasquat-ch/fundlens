-- check: state
-- ballot_measure's key measure_id is never null and never repeated (NEU-3139): two questions of a
-- cycle with one number would be one page and each other's money.
SELECT measure_id, count(*) AS copies
FROM ballot_measure
GROUP BY measure_id
HAVING measure_id IS NULL OR count(*) > 1;
