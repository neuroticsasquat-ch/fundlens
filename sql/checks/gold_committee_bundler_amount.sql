-- committee_bundler lists every bundler silver holds for a committee committee_cycle holds, once,
-- and the amount it lists for a committee in a cycle is the one silver sums (every-FEC-dollar spec
-- §9, NEU-3156): nothing is lost to a join and no bundler is listed twice.
WITH listed AS (
    SELECT cycle, committee_id, count(*) AS bundlers, sum(amount) AS amount
    FROM committee_bundler
    GROUP BY cycle, committee_id
),
held AS (
    SELECT bundler.cycle, bundler.committee_id, count(*) AS bundlers, sum(bundler.amount) AS amount
    FROM silver.bundler AS bundler
    JOIN committee_cycle USING (cycle, committee_id)
    GROUP BY bundler.cycle, bundler.committee_id
)
SELECT
    coalesce(listed.cycle, held.cycle) AS cycle,
    coalesce(listed.committee_id, held.committee_id) AS committee_id,
    listed.bundlers AS listed_bundlers,
    held.bundlers AS silver_bundlers,
    listed.amount AS listed_amount,
    held.amount AS silver_amount
FROM listed
FULL JOIN held USING (cycle, committee_id)
WHERE listed.bundlers IS DISTINCT FROM held.bundlers
    OR listed.amount IS DISTINCT FROM held.amount;
