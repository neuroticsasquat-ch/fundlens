-- ballot_measure (state foundation spec §7): one row per ballot measure of each state's cycles, with
-- each side's money.
--
-- raised and in_kind are its committees' added up (31_ballot_measure_committee.sql). A side with no
-- committee has 0 of each; one whose committees have all filed nothing yet has NULL. What one
-- committee gave another on its own side is in the receipts of both, so it is in raised twice. The
-- 2024 and 2026 cycles have one such gift, of $5,000.
--
-- spending is what others spent for or against the measure (silver ballot_measure_spending), never
-- part of raised, which is receipts: NULL where the cycle's build does not hold it (silver_held).
--
-- No figure here is to be added up across measures: a committee on several is whole in each.
CREATE TABLE ballot_measure AS
WITH committees AS (
    SELECT
        measure_id,
        count(*) FILTER (side = 'support') AS count_support,
        count(*) FILTER (side = 'oppose') AS count_oppose,
        sum(raised) FILTER (side = 'support') AS raised_support,
        sum(raised) FILTER (side = 'oppose') AS raised_oppose,
        sum(in_kind) FILTER (side = 'support') AS in_kind_support,
        sum(in_kind) FILTER (side = 'oppose') AS in_kind_oppose
    FROM ballot_measure_committee
    GROUP BY measure_id
),
spent AS (
    SELECT
        measure_id,
        sum(amount) FILTER (side = 'support') AS support,
        sum(amount) FILTER (side = 'oppose') AS oppose
    FROM silver.ballot_measure_spending
    GROUP BY measure_id
),
side AS (
    SELECT
        measure.*,
        coalesce(committees.count_support, 0) AS count_support,
        coalesce(committees.count_oppose, 0) AS count_oppose,
        committees.* EXCLUDE (measure_id, count_support, count_oppose),
        spent.support AS spent_support,
        spent.oppose AS spent_oppose,
        EXISTS (
            SELECT 1
            FROM silver_held AS held
            WHERE held.silver_table = 'ballot_measure_spending'
                AND held.jurisdiction = measure.jurisdiction
                AND held.cycle = measure.cycle
        ) AS has_spending
    FROM silver.ballot_measure AS measure
    LEFT JOIN committees USING (measure_id)
    LEFT JOIN spent USING (measure_id)
)
SELECT
    measure_id,
    jurisdiction,
    CAST(cycle AS INTEGER) AS cycle,
    CAST(number AS INTEGER) AS number,
    title,
    election_date,
    CAST(CASE WHEN count_support = 0 THEN 0 ELSE raised_support END AS DECIMAL(16, 2))
        AS raised_support,
    CAST(CASE WHEN count_oppose = 0 THEN 0 ELSE raised_oppose END AS DECIMAL(16, 2))
        AS raised_oppose,
    CAST(CASE WHEN count_support = 0 THEN 0 ELSE in_kind_support END AS DECIMAL(16, 2))
        AS in_kind_support,
    CAST(CASE WHEN count_oppose = 0 THEN 0 ELSE in_kind_oppose END AS DECIMAL(16, 2))
        AS in_kind_oppose,
    CASE WHEN has_spending THEN CAST(coalesce(spent_support, 0) AS DECIMAL(16, 2)) END
        AS spending_support,
    CASE WHEN has_spending THEN CAST(coalesce(spent_oppose, 0) AS DECIMAL(16, 2)) END
        AS spending_oppose,
    CAST(count_support AS INTEGER) AS committee_count_support,
    CAST(count_oppose AS INTEGER) AS committee_count_oppose
FROM side;
