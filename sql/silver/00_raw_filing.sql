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
-- rounded up to even.
--
-- Paper filings (NEU-3157) are rows of `electronic_filing` too, read from docquery's files in
-- FEC's paper formats (`version` P1.0 to P3.4, `day` `paper`). A paper filing's header names no
-- filing it amends, so a paper Form 3, 3X or 3P joins an electronic chain by committee and
-- coverage end (Q6): it is taken to amend the lowest-numbered electronic Form 3, 3X or 3P of its
-- committee that ends on the same date, and so is in that chain, where R1 counts it if it is the
-- latest. An electronic filing that names a paper one in its header is followed to it. Any other
-- paper filing is a chain of its own.
CREATE TABLE raw_filing AS
WITH RECURSIVE link AS (
    SELECT
        electronic_filing.filing,
        coalesce(
            electronic_filing.amends,
            CASE
                WHEN
                    electronic_filing.version LIKE 'P%'
                    AND regexp_replace(upper(electronic_filing.form), '[NAT]$', '')
                    IN ('F3', 'F3X', 'F3P')
                    AND electronic_filing.committee_id IS NOT NULL
                    AND electronic_filing.coverage_through IS NOT NULL
                    -- A paper filing an electronic one amends starts a chain of its own: linking it
                    -- up would close a loop through that amendment.
                    AND NOT EXISTS (
                        SELECT 1
                        FROM electronic_filing AS amender
                        WHERE amender.amends = electronic_filing.filing
                    )
                    THEN (
                        SELECT min(held.filing)
                        FROM electronic_filing AS held
                        WHERE
                            held.version NOT LIKE 'P%'
                            AND held.committee_id = electronic_filing.committee_id
                            AND held.coverage_through = electronic_filing.coverage_through
                            AND regexp_replace(upper(held.form), '[NAT]$', '')
                            IN ('F3', 'F3X', 'F3P')
                    )
            END
        ) AS amends_link
    FROM electronic_filing
),

walk(filing, node, depth) AS (
    SELECT filing, coalesce(amends_link, filing), 0
    FROM link
    UNION ALL
    SELECT walk.filing, held.amends_link, walk.depth + 1
    FROM walk
    JOIN link AS held ON held.filing = walk.node
    WHERE held.amends_link IS NOT NULL AND held.amends_link <> walk.node AND walk.depth < 50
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
