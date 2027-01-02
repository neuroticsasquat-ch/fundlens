-- check: each cycle
-- A candidate's own money is never a top donor (spec §2): every top-donor row's amount is exactly
-- the donor's gifts to its race, candidate or committee net of refunds, the recipient candidate's
-- own money left out. A row of own money alone has no such gifts; one with own money added is
-- larger than them. Each list is one cycle's, a race's its own cycle's, so each run checks one
-- cycle's lists against that cycle's gifts: `gift` is read three times, so DuckDB holds it whole,
-- and every cycle's at once ran a load out of 55.8 GiB of spill (docs/capacity.md, NEU-3493).
WITH gift AS (
    SELECT donor_id, candidate_id, recipient_committee_id, amount
    FROM silver.contribution
    WHERE cycle = {cycle} AND NOT is_self_funding AND donor_id IS NOT NULL
)
SELECT 'race_top_donor' AS "table", top.race_id AS group_id, top.donor_id, top.amount
FROM race_top_donor AS top
JOIN race ON race.race_id = top.race_id AND race.cycle = {cycle}
WHERE top.amount IS DISTINCT FROM (
    SELECT sum(gift.amount)
    FROM gift
    JOIN candidate_cycle
        ON candidate_cycle.cycle = {cycle} AND candidate_cycle.candidate_id = gift.candidate_id
    WHERE candidate_cycle.race_id = top.race_id AND gift.donor_id = top.donor_id
)
UNION ALL
SELECT 'candidate_top_donor', top.candidate_id, top.donor_id, top.amount
FROM candidate_top_donor AS top
WHERE top.cycle = {cycle} AND top.amount IS DISTINCT FROM (
    SELECT sum(gift.amount)
    FROM gift
    WHERE gift.candidate_id = top.candidate_id AND gift.donor_id = top.donor_id
)
UNION ALL
SELECT 'committee_top_donor', top.committee_id, top.donor_id, top.amount
FROM committee_top_donor AS top
WHERE top.cycle = {cycle} AND top.amount IS DISTINCT FROM (
    SELECT sum(gift.amount)
    FROM gift
    WHERE gift.recipient_committee_id = top.committee_id AND gift.donor_id = top.donor_id
);
