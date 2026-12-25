-- Every candidate a committee names is a candidate of the cycle: a segregated fund can name a party
-- committee, or somebody who filed nothing in it.
SELECT committee_id, candidate_id
FROM committee
WHERE candidate_id IS NOT NULL
    AND candidate_id NOT IN (SELECT candidate_id FROM candidate);
