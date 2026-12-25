-- A cycle row totals its own jurisdiction's contributions and no other's (state foundation spec
-- §3.4): a federal row holding a state's money, or the reverse, fails here.
SELECT
    gold.jurisdiction,
    gold.cycle,
    gold.contribution_count,
    gold.total_amount,
    coalesce(silver.contribution_count, 0) AS silver_count,
    coalesce(silver.total_amount, 0) AS silver_amount
FROM cycle AS gold
LEFT JOIN (
    SELECT jurisdiction, cycle, count(*) AS contribution_count, sum(amount) AS total_amount
    FROM silver.contribution
    GROUP BY jurisdiction, cycle
) AS silver USING (jurisdiction, cycle)
WHERE gold.contribution_count <> coalesce(silver.contribution_count, 0)
    OR gold.total_amount <> coalesce(silver.total_amount, 0);
