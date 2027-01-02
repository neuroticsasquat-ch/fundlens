-- Ranks run 1..n without a gap or a tie in every top-N group.
SELECT 'race_top_committee' AS "table", race_id AS group_id, count(*) AS rows, min(rank) AS first, max(rank) AS last
FROM race_top_committee
GROUP BY race_id
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'race_top_spender', race_id, count(*), min(rank), max(rank)
FROM race_top_spender
GROUP BY race_id
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_top_recipient', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_top_recipient
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'race_top_donor', race_id, count(*), min(rank), max(rank)
FROM race_top_donor
GROUP BY race_id
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'candidate_top_donor', candidate_id || '/' || cycle, count(*), min(rank), max(rank)
FROM candidate_top_donor
GROUP BY candidate_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_top_donor', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_top_donor
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_top_organization', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_top_organization
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_top_payee', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_top_payee
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_loan', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_loan
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_debt', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_debt
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'committee_bundler', committee_id || '/' || cycle, count(*), min(rank), max(rank)
FROM committee_bundler
GROUP BY committee_id, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'payee_top_payer', payee_id || '/' || jurisdiction || '/' || cycle, count(*), min(rank), max(rank)
FROM payee_top_payer
GROUP BY payee_id, jurisdiction, cycle
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'donor_top_recipient', CAST(donor_id AS VARCHAR), count(*), min(rank), max(rank)
FROM donor_top_recipient
GROUP BY donor_id
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*)
UNION ALL
SELECT 'ballot_measure_top_donor', measure_id || '/' || side, count(*), min(rank), max(rank)
FROM ballot_measure_top_donor
GROUP BY measure_id, side
HAVING min(rank) <> 1 OR max(rank) <> count(*) OR count(DISTINCT rank) <> count(*);
