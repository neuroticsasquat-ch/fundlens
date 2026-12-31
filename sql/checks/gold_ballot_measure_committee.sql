-- Each committee on a ballot measure is one silver lists, with the receipts its reports give, and is
-- marked shared exactly when it is on another measure of the cycle; and each side's gifts in kind are
-- its committees' added up (state foundation spec §7).
WITH expected AS (
    SELECT
        listed.measure_id,
        listed.committee_id,
        listed.side,
        reported.receipts,
        (
            SELECT count(DISTINCT other.measure_id)
            FROM silver.ballot_measure_committee AS other
            WHERE other.cycle = listed.cycle AND other.committee_id = listed.committee_id
        ) AS measures
    FROM silver.ballot_measure_committee AS listed
    LEFT JOIN silver.reported_total AS reported USING (cycle, committee_id)
)
SELECT 'committee' AS wrong, measure_id, committee_id AS id
FROM ballot_measure_committee AS built
FULL JOIN expected USING (measure_id, committee_id)
WHERE built.side IS DISTINCT FROM expected.side
    OR built.raised IS DISTINCT FROM expected.receipts
    OR built.is_shared IS DISTINCT FROM (expected.measures > 1)
UNION ALL
SELECT 'in kind', measure.measure_id, side.side
FROM ballot_measure AS measure
CROSS JOIN (VALUES ('support'), ('oppose')) AS side(side)
LEFT JOIN (
    SELECT measure_id, side, sum(in_kind) AS in_kind
    FROM ballot_measure_committee
    GROUP BY measure_id, side
) AS given
    ON given.measure_id = measure.measure_id AND given.side = side.side
WHERE coalesce(given.in_kind, 0) <> coalesce(
    CASE side.side WHEN 'support' THEN measure.in_kind_support ELSE measure.in_kind_oppose END, 0
);
