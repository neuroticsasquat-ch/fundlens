-- A candidate's loans are the rows naming them (NEU-3154): the candidate page's lookup, over the
-- few rows that have a candidate.
CREATE INDEX committee_loan_candidate ON gold_build.committee_loan (candidate_id, cycle)
WHERE candidate_id IS NOT NULL;
