-- check: federal
-- No electioneering communication on or after a handoff (fec/handoffs.csv), or undated, names the
-- candidate the committee was handed from (NEU-2277), as
-- silver_independent_expenditure_handoff.sql holds of expenditures.
SELECT spending.source_record_id, spending.candidate_id, spending.date, handoff.handoff_date
FROM electioneering_communication AS spending
JOIN handoff ON handoff.from_candidate_id = spending.candidate_id
WHERE spending.date IS NULL OR spending.date >= handoff.handoff_date;
