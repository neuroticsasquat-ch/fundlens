-- ballot_measure_committee (state foundation spec §7): each committee on a side of a ballot
-- measure, with the money it raised in the cycle. No federal row: nothing federal is put to voters.
--
-- raised is its receipts as its own reports give them (silver reported_total): the money that
-- reached its account. NULL, never 0, where it filed no report in the cycle; it then has no
-- committee row either, so no name and no page.
--
-- in_kind is the goods and services its reports itemize as given to it, which no receipts total
-- holds, so it is never part of raised, though the top donors count both. It can be the greater: the
-- committee for 2024's question 2 reported $950,000 of receipts and $15,600,360.49 in kind. OCPF's
-- reports give an unitemized figure too, 0 for every committee of 2024 and 2026 (2026-12-31).
-- Silver tells a gift in kind by its regulator's own item code, so each source is named here. NULL
-- for a source that is not, and, as raised is, for a committee that has filed nothing.
--
-- is_shared says the committee is on another measure of the cycle too. Its money is then whole in
-- each one's figures, since its receipts are not split by measure (OCPF ties some spending and gifts
-- in kind to one), and no figure adds measures together.
CREATE TABLE ballot_measure_committee AS
WITH in_kind AS (
    SELECT cycle, committee_id, sum(amount) AS amount
    FROM (
        SELECT cycle, source, transaction_type, recipient_committee_id AS committee_id, amount
        FROM silver.contribution
        WHERE jurisdiction <> 'US'
        UNION ALL
        SELECT cycle, source, transaction_type, recipient_committee_id, amount
        FROM silver.organization_receipt
        WHERE jurisdiction <> 'US'
        UNION ALL
        SELECT cycle, source, transaction_type, to_committee_id, amount
        FROM silver.committee_transfer
        WHERE jurisdiction <> 'US' AND side = 'receipt'
    ) AS gift
    WHERE source = 'ocpf' AND transaction_type IN ('401', '402', '403', '405')
    GROUP BY cycle, committee_id
)
SELECT
    listed.measure_id,
    listed.committee_id,
    CAST(listed.cycle AS INTEGER) AS cycle,
    listed.side,
    committee.name,
    CAST(reported.receipts AS DECIMAL(16, 2)) AS raised,
    CASE
        WHEN listed.source = 'ocpf' AND reported.committee_id IS NOT NULL
            THEN CAST(coalesce(in_kind.amount, 0) AS DECIMAL(16, 2))
    END AS in_kind,
    count(*) OVER (PARTITION BY listed.cycle, listed.committee_id) > 1 AS is_shared
FROM silver.ballot_measure_committee AS listed
LEFT JOIN silver.committee AS committee USING (cycle, committee_id)
LEFT JOIN silver.reported_total AS reported USING (cycle, committee_id)
LEFT JOIN in_kind USING (cycle, committee_id);
