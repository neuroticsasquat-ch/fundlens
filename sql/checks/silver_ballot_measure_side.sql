-- check: state
-- Everything on a ballot measure is on one of its two sides, and the measure is one of the
-- cycle's (NEU-3139): money with neither would be in no total.
SELECT in_table, id, measure_id, side
FROM (
    SELECT 'ballot_measure_committee' AS in_table, committee_id AS id, measure_id, side
    FROM ballot_measure_committee
    UNION ALL
    SELECT 'ballot_measure_spending', CAST(source_record_id AS VARCHAR), measure_id, side
    FROM ballot_measure_spending
) AS listed
WHERE side IS NULL
    OR side NOT IN ('support', 'oppose')
    OR NOT EXISTS (SELECT 1 FROM ballot_measure AS m WHERE m.measure_id = listed.measure_id);
