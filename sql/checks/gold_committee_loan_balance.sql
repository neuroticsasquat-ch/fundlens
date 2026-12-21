-- committee_loan lists every loan silver holds for a committee committee_cycle holds, once, and
-- the balance it lists for a committee in a cycle is the one silver sums (every-FEC-dollar spec §9,
-- NEU-3154): nothing is lost to a join and no loan is listed twice.
WITH listed AS (
    SELECT cycle, committee_id, count(*) AS loans, sum(balance) AS balance, sum(original_amount) AS original
    FROM committee_loan
    GROUP BY cycle, committee_id
),
held AS (
    SELECT loan.cycle, loan.committee_id, count(*) AS loans, sum(loan.balance) AS balance, sum(loan.original_amount) AS original
    FROM silver.loan AS loan
    JOIN committee_cycle USING (cycle, committee_id)
    GROUP BY loan.cycle, loan.committee_id
)
SELECT
    coalesce(listed.cycle, held.cycle) AS cycle,
    coalesce(listed.committee_id, held.committee_id) AS committee_id,
    listed.loans AS listed_loans,
    held.loans AS silver_loans,
    listed.balance AS listed_balance,
    held.balance AS silver_balance
FROM listed
FULL JOIN held USING (cycle, committee_id)
WHERE listed.loans IS DISTINCT FROM held.loans
    OR listed.balance IS DISTINCT FROM held.balance
    OR listed.original IS DISTINCT FROM held.original;
