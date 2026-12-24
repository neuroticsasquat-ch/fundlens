-- check: schema
-- Every leadership PAC is a committee of the cycle (every-FEC-dollar spec §7.3, NEU-2175): the
-- model drops a file row naming no committee of the cycle (NEU-2572), so a row here is the model's
-- defect, and a PAC no committee page could show.
SELECT committee_id, sponsor_name
FROM leadership_pac
WHERE NOT EXISTS (
    SELECT 1
    FROM committee
    WHERE committee.committee_id = leadership_pac.committee_id
);
