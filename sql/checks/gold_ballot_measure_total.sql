-- Each side of a ballot measure raised exactly what its committees' reports give as receipts, those
-- of a committee on several measures whole in each, and others spent on it exactly what silver holds
-- (state foundation spec §7). gold_ballot_measure_committee.sql holds the committees' own rows.
WITH side AS (
    SELECT measure_id, unnest(['support', 'oppose']) AS side
    FROM silver.ballot_measure
),
expected AS (
    SELECT
        side.measure_id,
        side.side,
        (
            SELECT sum(reported.receipts)
            FROM silver.ballot_measure_committee AS listed
            JOIN silver.reported_total AS reported USING (cycle, committee_id)
            WHERE listed.measure_id = side.measure_id AND listed.side = side.side
        ) AS raised,
        (
            SELECT count(*)
            FROM silver.ballot_measure_committee AS listed
            WHERE listed.measure_id = side.measure_id AND listed.side = side.side
        ) AS committees,
        (
            SELECT sum(amount)
            FROM silver.ballot_measure_spending AS spent
            WHERE spent.measure_id = side.measure_id AND spent.side = side.side
        ) AS spending
    FROM side
),
total AS (
    SELECT
        measure_id,
        'support' AS side,
        raised_support AS raised,
        spending_support AS spending,
        committee_count_support AS committees
    FROM ballot_measure
    UNION ALL
    SELECT measure_id, 'oppose', raised_oppose, spending_oppose, committee_count_oppose
    FROM ballot_measure
)
SELECT
    measure_id,
    side,
    total.raised,
    expected.raised AS receipts,
    total.spending,
    expected.spending AS spent,
    total.committees,
    expected.committees AS listed
FROM expected
FULL JOIN total USING (measure_id, side)
WHERE coalesce(total.raised, 0) <> coalesce(expected.raised, 0)
    OR coalesce(total.spending, 0) <> coalesce(expected.spending, 0)
    OR total.committees IS DISTINCT FROM expected.committees
    -- A committee that has filed nothing is no $0
    OR (total.raised IS NULL) <> (expected.committees > 0 AND expected.raised IS NULL);
