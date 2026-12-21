-- A candidate's bundlers are the rows naming them (NEU-3156): the candidate page's lookup, over
-- the few rows that have a candidate.
CREATE INDEX committee_bundler_candidate ON gold_build.committee_bundler (candidate_id, cycle)
WHERE candidate_id IS NOT NULL;
