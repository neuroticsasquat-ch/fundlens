-- check: schema
-- Every expenditure is attached to a candidate of the cycle that is no alias (NEU-2127) and to that
-- candidate's race, or to neither (NEU-2057). A spender may name an id the cycle lacks or a
-- candidate whose seat is not up (1,282 of 2024's IE rows, $54.4M, name an id `cn` lacks or none),
-- so an unattached row is kept, in its spender's ie_total alone; what this fails on is a row
-- attached to the wrong candidate or race.
SELECT spending.source_record_id, spending.candidate_id, spending.race_id, spending.kind
FROM independent_expenditure AS spending
LEFT JOIN candidate USING (candidate_id)
WHERE (
        spending.candidate_id IS NOT NULL
        AND (candidate.candidate_id IS NULL OR candidate.alias_of IS NOT NULL)
    )
    OR spending.race_id IS DISTINCT FROM candidate.race_id;
