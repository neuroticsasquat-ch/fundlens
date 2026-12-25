-- cycle (spec §7.1): one row per jurisdiction and cycle gold holds (NEU-2059, state foundation
-- spec §3.4), each cycle of the seat calendars the builds read. total_amount is every counted
-- contribution of that jurisdiction's cycle, self-funding included (expected.yaml's
-- contributions.total_amount): a state's money is never in a federal row.
CREATE TABLE cycle AS
WITH races AS (
    SELECT jurisdiction, cycle, count(*) AS race_count
    FROM race
    GROUP BY jurisdiction, cycle
),
contributions AS (
    SELECT jurisdiction, cycle, count(*) AS contribution_count, sum(amount) AS total_amount
    FROM silver.contribution
    GROUP BY jurisdiction, cycle
)
SELECT
    cycles.jurisdiction,
    CAST(cycles.cycle AS INTEGER) AS cycle,
    CAST(coalesce(races.race_count, 0) AS INTEGER) AS race_count,
    CAST(coalesce(contributions.contribution_count, 0) AS BIGINT) AS contribution_count,
    CAST(coalesce(contributions.total_amount, 0) AS DECIMAL(16, 2)) AS total_amount
FROM (SELECT DISTINCT jurisdiction, cycle FROM silver.race) AS cycles
LEFT JOIN races USING (jurisdiction, cycle)
LEFT JOIN contributions USING (jurisdiction, cycle);
