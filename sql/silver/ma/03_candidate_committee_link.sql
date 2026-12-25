-- candidate_committee_link (state foundation spec §3.2): each committee and the candidate it
-- names. A candidate's own committee is principal (P). A segregated fund's link is unauthorized
-- (U), so the money it holds is not credited to the candidate's campaign.
CREATE TABLE candidate_committee_link AS
SELECT
    cycle,
    candidate_id,
    committee_id,
    source,
    jurisdiction,
    type AS committee_type,
    coalesce(designation, 'U') AS designation,
    NULL::BIGINT AS linkage_id
FROM committee
WHERE candidate_id IS NOT NULL;
