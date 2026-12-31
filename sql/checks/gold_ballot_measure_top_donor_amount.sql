-- Every row of a ballot measure's top donors has the one id its kind names, and its amount is what
-- that donor, organization or committee gave the side's committees in silver, net of refunds, a
-- candidate's own money and the costs coming back to a committee left out.
WITH gift AS (
    SELECT
        cycle,
        recipient_committee_id AS committee_id,
        'donor' AS kind,
        CAST(donor_id AS VARCHAR) AS giver,
        amount
    FROM silver.contribution
    WHERE jurisdiction <> 'US' AND NOT is_self_funding
    UNION ALL
    SELECT cycle, recipient_committee_id, 'organization', organization_key, amount
    FROM silver.organization_receipt
    WHERE jurisdiction <> 'US' AND is_returned_cost IS NOT TRUE
    UNION ALL
    SELECT cycle, to_committee_id, 'committee', from_committee_id, amount
    FROM silver.committee_transfer
    WHERE jurisdiction <> 'US' AND side = 'receipt'
),
given AS (
    SELECT listed.measure_id, listed.side, gift.kind, gift.giver, sum(gift.amount) AS amount
    FROM gift
    JOIN silver.ballot_measure_committee AS listed USING (cycle, committee_id)
    WHERE gift.giver IS NOT NULL
    GROUP BY listed.measure_id, listed.side, gift.kind, gift.giver
)
SELECT
    top.measure_id,
    top.side,
    top.rank,
    top.kind,
    top.name,
    top.amount,
    given.amount AS silver_amount
FROM ballot_measure_top_donor AS top
LEFT JOIN given
    ON given.measure_id = top.measure_id
    AND given.side = top.side
    AND given.kind = top.kind
    AND given.giver = CASE top.kind
        WHEN 'donor' THEN CAST(top.donor_id AS VARCHAR)
        WHEN 'organization' THEN top.organization_key
        WHEN 'committee' THEN top.committee_id
    END
WHERE given.amount IS DISTINCT FROM top.amount
    OR CAST(top.donor_id IS NOT NULL AS INTEGER)
        + CAST(top.organization_key IS NOT NULL AS INTEGER)
        + CAST(top.committee_id IS NOT NULL AS INTEGER) <> 1;
