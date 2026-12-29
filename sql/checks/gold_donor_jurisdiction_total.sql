-- A donor's total is the sum of its split by jurisdiction (state foundation spec §3.4), and every
-- donor has a split: a page never shows a total its parts do not add up to.
SELECT donor_id, donor.total_all_cycles, split.amount
FROM donor
FULL JOIN (
    SELECT donor_id, sum(amount) AS amount
    FROM donor_jurisdiction
    GROUP BY donor_id
) AS split USING (donor_id)
WHERE donor.total_all_cycles IS DISTINCT FROM split.amount;
