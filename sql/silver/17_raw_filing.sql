-- raw_filing (every-FEC-dollar spec §9, ADR-0018, NEU-3153): one row per raw electronic filing of
-- the cycle, from `electronic_filing` (the day zips in bronze, read by `fec.raw_filings`), with the
-- amendment chain it is in and whether it is the filing of that chain that counts.
--
-- The chain. An amendment names the filing it amends in its header (`amends`, from `FEC-<number>`),
-- which may itself be an amendment: following those to a filing that names none, or none held,
-- gives the chain's root. The walk is bounded, so a header that names itself or loops ends.
--
-- Which filing counts (R1, NEU-2181 Q6, ADR-0018): the latest of each chain, by filing number,
-- never an earlier one, even where FEC's own figure adds it. Where two chains of one committee
-- end on the same coverage date, only the later one counts (Q6h): a committee sometimes files a
-- report again as a new filing that names nothing, and the first was then replaced without being
-- amended, which FEC flags as not the most recent. That tie-break is made for the Form 3, 3X and
-- 3P reports only, the ones whose coverage ends once per committee; a notice, a Form 24 or another
-- filer's own Form 5 shares a date with others that stand beside it. Filings are read over every
-- cycle the days hold, so an amendment filed in a later cycle replaces its original here; the
-- rows kept are the cycle's.
--
-- The cycle is the coverage end's, else the date signed's, else the archive day's: the year,
-- rounded up to even. Paper filings join a chain by committee and coverage end once the paper
-- ticket brings them (spec §9, NEU-3157).
CREATE TABLE raw_filing AS
WITH RECURSIVE walk(filing, node, depth) AS (
    SELECT filing, coalesce(amends, filing), 0
    FROM electronic_filing
    UNION ALL
    SELECT walk.filing, held.amends, walk.depth + 1
    FROM walk
    JOIN electronic_filing AS held ON held.filing = walk.node
    WHERE held.amends IS NOT NULL AND held.amends <> walk.node AND walk.depth < 50
),
chain AS (
    SELECT filing, arg_max(node, depth) AS root
    FROM walk
    GROUP BY filing
),
chained AS (
    SELECT
        electronic_filing.*,
        chain.root,
        regexp_replace(upper(electronic_filing.form), '[NAT]$', '') AS family,
        electronic_filing.filing
            = max(electronic_filing.filing)
                OVER (PARTITION BY chain.root) AS latest_of_chain
    FROM electronic_filing
    JOIN chain ON chain.filing = electronic_filing.filing
),
counted AS (
    SELECT
        *,
        latest_of_chain
        AND (
            committee_id IS NULL
            OR coverage_through IS NULL
            OR family NOT IN ('F3', 'F3X', 'F3P')
            OR filing
            = max(filing) FILTER (WHERE latest_of_chain)
                OVER (PARTITION BY committee_id, family, coverage_through)
        ) AS is_counted,
        coalesce(coverage_through, date_signed, archive_day) AS cycle_date
    FROM chained
)
SELECT
    CAST(year(cycle_date) + year(cycle_date) % 2 AS INTEGER) AS cycle,
    'fec' AS source,
    filing AS source_record_id,
    'US' AS jurisdiction,
    committee_id,
    form,
    report_code,
    coverage_from AS coverage_start,
    coverage_through AS coverage_end,
    date_signed,
    version AS format_version,
    amends AS amends_file_num,
    root AS chain_root_file_num,
    is_counted AS counted
FROM counted
WHERE year(cycle_date) + year(cycle_date) % 2 = {cycle};
