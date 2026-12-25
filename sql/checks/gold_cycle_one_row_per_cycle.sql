-- Gold holds every cycle the build read (NEU-2059): cycle has exactly one row per jurisdiction
-- and cycle of the seat calendars (state foundation spec §3.4), and no other.
SELECT
    coalesce(silver.jurisdiction, gold.jurisdiction) AS jurisdiction,
    coalesce(silver.cycle, gold.cycle) AS cycle,
    count(gold.cycle) AS rows
FROM (SELECT DISTINCT jurisdiction, cycle FROM silver.race) AS silver
FULL JOIN cycle AS gold USING (jurisdiction, cycle)
GROUP BY ALL
HAVING count(gold.cycle) <> 1 OR bool_or(silver.cycle IS NULL);
