-- Every row of a ballot measure's top donors has the one id its kind names, and its amount is what
-- that donor, contributor, organization or committee gave the side's committees in silver, net of
-- refunds, a candidate's own money and the costs coming back to a committee left out. And nobody who
-- belongs in a side's 100 is missing: a giver with no row gave no more than the least row of a full
-- list. A missing one has no rank and no amount. A committee with no committee row is in no list, nor
-- is a contributor while the state's cycle has no gift with a donor.
WITH gift AS (
    SELECT
        cycle,
        recipient_committee_id AS committee_id,
        CASE WHEN donor_id IS NULL THEN 'contributor' ELSE 'donor' END AS kind,
        coalesce(CAST(donor_id AS VARCHAR), contributor_key) AS giver,
        amount
    FROM silver.contribution
    WHERE jurisdiction <> 'US'
        AND NOT is_self_funding
        AND (jurisdiction, cycle) IN (
            SELECT DISTINCT (jurisdiction, cycle)
            FROM silver.contribution
            WHERE jurisdiction <> 'US' AND donor_id IS NOT NULL
        )
    UNION ALL
    SELECT cycle, recipient_committee_id, 'organization', organization_key, amount
    FROM silver.organization_receipt
    WHERE jurisdiction <> 'US' AND is_returned_cost IS NOT TRUE
    UNION ALL
    SELECT cycle, to_committee_id, 'committee', from_committee_id, amount
    FROM silver.committee_transfer AS transfer
    WHERE jurisdiction <> 'US'
        AND side = 'receipt'
        AND EXISTS (
            SELECT 1
            FROM silver.committee AS giver
            WHERE giver.cycle = transfer.cycle AND giver.committee_id = transfer.from_committee_id
        )
),
given AS (
    SELECT listed.measure_id, listed.side, gift.kind, gift.giver, sum(gift.amount) AS amount
    FROM gift
    JOIN silver.ballot_measure_committee AS listed USING (cycle, committee_id)
    WHERE gift.giver IS NOT NULL
    GROUP BY listed.measure_id, listed.side, gift.kind, gift.giver
),
top AS (
    SELECT
        *,
        CASE kind
            WHEN 'donor' THEN CAST(donor_id AS VARCHAR)
            WHEN 'contributor' THEN contributor_key
            WHEN 'organization' THEN organization_key
            WHEN 'committee' THEN committee_id
        END AS giver,
        CAST(donor_id IS NOT NULL AS INTEGER)
            + CAST(contributor_key IS NOT NULL AS INTEGER)
            + CAST(organization_key IS NOT NULL AS INTEGER)
            + CAST(committee_id IS NOT NULL AS INTEGER) AS ids
    FROM ballot_measure_top_donor
),
-- What a giver must have given more than to belong in the list: nothing, until it is full.
bar AS (
    SELECT measure_id, side, CASE WHEN count(*) >= 100 THEN min(amount) ELSE 0 END AS amount
    FROM top
    GROUP BY measure_id, side
)
SELECT
    top.measure_id,
    top.side,
    top.rank,
    top.kind,
    top.giver,
    top.name,
    top.amount,
    given.amount AS silver_amount
FROM top
LEFT JOIN given USING (measure_id, side, kind, giver)
WHERE given.amount IS DISTINCT FROM top.amount OR top.ids <> 1
UNION ALL
SELECT
    given.measure_id,
    given.side,
    NULL,
    given.kind,
    given.giver,
    NULL,
    NULL,
    given.amount
FROM given
LEFT JOIN bar USING (measure_id, side)
WHERE given.amount > coalesce(bar.amount, 0)
    AND NOT EXISTS (
        SELECT 1
        FROM top
        WHERE top.measure_id = given.measure_id
            AND top.side = given.side
            AND top.kind = given.kind
            AND top.giver = given.giver
    );
