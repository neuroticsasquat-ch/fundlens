-- check: state
-- ballot_measure_committee's key (measure_id, committee_id) is never null and never repeated
-- (NEU-3139): a committee twice on a measure is counted twice, or is on both its sides.
SELECT measure_id, committee_id, count(*) AS copies, string_agg(side, ', ' ORDER BY side) AS sides
FROM ballot_measure_committee
GROUP BY measure_id, committee_id
HAVING measure_id IS NULL OR committee_id IS NULL OR count(*) > 1;
