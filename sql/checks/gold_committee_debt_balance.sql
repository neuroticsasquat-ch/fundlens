-- committee_debt lists every debt silver holds for a committee committee_cycle holds, once, and
-- the balance it lists for a committee in a cycle is the one silver sums (every-FEC-dollar spec §9,
-- NEU-3155): nothing is lost to a join and no debt is listed twice.
WITH listed AS (
    SELECT cycle, committee_id, count(*) AS debts, sum(balance) AS balance
    FROM committee_debt
    GROUP BY cycle, committee_id
),
held AS (
    SELECT debt.cycle, debt.committee_id, count(*) AS debts, sum(debt.balance) AS balance
    FROM silver.debt AS debt
    JOIN committee_cycle USING (cycle, committee_id)
    GROUP BY debt.cycle, debt.committee_id
)
SELECT
    coalesce(listed.cycle, held.cycle) AS cycle,
    coalesce(listed.committee_id, held.committee_id) AS committee_id,
    listed.debts AS listed_debts,
    held.debts AS silver_debts,
    listed.balance AS listed_balance,
    held.balance AS silver_balance
FROM listed
FULL JOIN held USING (cycle, committee_id)
WHERE listed.debts IS DISTINCT FROM held.debts
    OR listed.balance IS DISTINCT FROM held.balance;
