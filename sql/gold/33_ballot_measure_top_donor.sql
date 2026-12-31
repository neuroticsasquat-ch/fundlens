-- ballot_measure_top_donor (state foundation spec §7): the 100 who gave most to a side of a ballot
-- measure, its committees taken together, net of refunds and gifts in kind included; one whose gifts
-- net to nothing or less is left out. kind says who, and which id the row has:
--
--   donor          a person (donor_id). A gift with no donor is in no list, as in every other
--   organization   by organization_key, never resolved (ADR-0011), under the spelling with the most
--                  money across its state's cycle, as committee_top_organization names one
--   committee      a committee that gave (committee_id is its own), as the receiver filed it. It may
--                  be on the same side. One with no committee row in the cycle has no page, and is
--                  left out, as in race_top_committee
--
-- Ranked together by amount, then kind, then id. A committee on several measures brings its donors
-- to each, whole, as its receipts are.
CREATE TABLE ballot_measure_top_donor AS
WITH given AS (
    SELECT
        listed.measure_id,
        listed.side,
        'donor' AS kind,
        gift.donor_id,
        CAST(NULL AS VARCHAR) AS organization_key,
        CAST(NULL AS VARCHAR) AS committee_id,
        donor.display_name AS name,
        sum(gift.amount) AS amount
    FROM silver.contribution AS gift
    JOIN silver.ballot_measure_committee AS listed
        ON listed.cycle = gift.cycle AND listed.committee_id = gift.recipient_committee_id
    LEFT JOIN donor ON donor.donor_id = gift.donor_id
    WHERE gift.jurisdiction <> 'US' AND NOT gift.is_self_funding AND gift.donor_id IS NOT NULL
    GROUP BY listed.measure_id, listed.side, gift.donor_id, donor.display_name
    UNION ALL
    SELECT
        listed.measure_id,
        listed.side,
        'organization',
        NULL,
        receipt.organization_key,
        NULL,
        spelling.name,
        sum(receipt.amount)
    FROM silver.organization_receipt AS receipt
    JOIN silver.ballot_measure_committee AS listed
        ON listed.cycle = receipt.cycle AND listed.committee_id = receipt.recipient_committee_id
    JOIN (
        SELECT jurisdiction, cycle, organization_key, organization_name AS name
        FROM silver.organization_receipt
        WHERE jurisdiction <> 'US'
            AND organization_key IS NOT NULL
            AND is_returned_cost IS NOT TRUE
        GROUP BY jurisdiction, cycle, organization_key, organization_name
        QUALIFY row_number() OVER (
            PARTITION BY jurisdiction, cycle, organization_key
            ORDER BY sum(amount) DESC, count(*) DESC, organization_name
        ) = 1
    ) AS spelling
        ON spelling.jurisdiction = receipt.jurisdiction
        AND spelling.cycle = receipt.cycle
        AND spelling.organization_key = receipt.organization_key
    WHERE receipt.jurisdiction <> 'US' AND receipt.is_returned_cost IS NOT TRUE
    GROUP BY listed.measure_id, listed.side, receipt.organization_key, spelling.name
    UNION ALL
    SELECT
        listed.measure_id,
        listed.side,
        'committee',
        NULL,
        NULL,
        gift.from_committee_id,
        giver.name,
        sum(gift.amount)
    FROM silver.committee_transfer AS gift
    JOIN silver.ballot_measure_committee AS listed
        ON listed.cycle = gift.cycle AND listed.committee_id = gift.to_committee_id
    JOIN silver.committee AS giver
        ON giver.cycle = gift.cycle AND giver.committee_id = gift.from_committee_id
    WHERE gift.jurisdiction <> 'US' AND gift.side = 'receipt'
    GROUP BY listed.measure_id, listed.side, gift.from_committee_id, giver.name
),
ranked AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY measure_id, side
            ORDER BY amount DESC, kind, donor_id, organization_key, committee_id
        ) AS rank
    FROM given
    WHERE amount > 0
)
SELECT
    measure_id,
    side,
    CAST(rank AS INTEGER) AS rank,
    kind,
    donor_id,
    organization_key,
    committee_id,
    name,
    CAST(amount AS DECIMAL(16, 2)) AS amount
FROM ranked
WHERE rank <= 100;
