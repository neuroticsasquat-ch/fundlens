-- check: federal
-- Every candidate standing this cycle has a race, or is a filing `fundlens seats --report`
-- recorded in app.unmatched_filing as matching no seat (spec §5.2). Standing this cycle is
-- 02_candidate.sql's rule: a filing for this cycle's year or the odd year before it, a House
-- incumbent's filing for the next election or the odd year after this one (NEU-2283, NEU-2287),
-- or a Senate filing `senate_filings.csv` lists for the cycle (NEU-2607).
SELECT candidate_id, office, state, district
FROM candidate
WHERE race_id IS NULL
    AND (
        election_year IN ({cycle} - 1, {cycle})
        OR (
            office = 'H'
            AND election_year IN ({cycle} + 1, {cycle} + 2)
            AND incumbent_challenger_open = 'I'
        )
        OR (office = 'S' AND candidate_id IN (SELECT candidate_id FROM senate_filing))
    )
    AND NOT EXISTS (
        SELECT 1 FROM unmatched_filing WHERE unmatched_filing.candidate_id = candidate.candidate_id
    );
