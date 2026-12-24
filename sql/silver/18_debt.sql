-- debt (every-FEC-dollar spec §9, ADR-0018, NEU-3155): one row per debt a committee's counted
-- filings list on Schedule D, at its latest balance, from the Schedule D records of the raw
-- filings (`electronic_target`, read by `fec.raw_filings`). The summary files give only one total
-- of debts owed, with no creditor and no purpose.
--
-- Every report restates the debts still owed, so Schedule D's rows are not debts: 2024's 110,701
-- rows of counted filings are 16,153 debts, and summing the rows ($1.07B) overstates what is owed
-- several times over (docs/spikes/raw-electronic-filings.md Q5e, whose $199M kept one line of
-- each debt). A debt is
-- the committee's, its creditor and the purpose, the key Q5e counted debts by: the creditor as
-- filed (the organization's name, else 'LAST, FIRST') and the purpose, both in capitals, so a
-- change of case or of spacing at the edge of a name is not a second debt. Q5e built a person's
-- name as `last || ', ' || first`; here a blank part is left out (`LAST`, not `LAST,`) and a name
-- of nothing is NULL, as silver `loan` does, which can differ from Q5e's count by a few rows.
-- The rest of the debt is
-- what its latest counted report lists: the one with the latest coverage end, then the higher
-- filing number. That report can list the debt on several lines, one for each invoice say, and
-- the balance is their sum (NEU-3338). The other columns are those of the line with the lowest
-- transaction id, so that the same filings always give the same row. Only a counted filing is read (`raw_filing.counted`, R1: the
-- latest of its amendment chain), so a debt an amendment dropped from its report is no debt of
-- that report.
--
-- Schedule D also lists the debts owed to the committee: line 9 (`SD9`), or line 11 on a Form 3P.
-- Only what the committee owes is its debt, so those records are left out (NEU-3336). The figures
-- from Q5e here counted both lines.
--
-- A debt outstanding for several cycles has a row in each, at its balance on the last report of
-- that cycle that lists it: a cycle's page shows what was owed at its close. `reports` is how many
-- counted filings of the cycle list it.
--
-- A debt is shown as filed, whoever files it. It is in no total fundlens computes, and nothing
-- here corrects one or drops it as implausible: C00840389's debts of tens of millions to its own
-- candidate (Q5f), where filed on line 12, are rows like any other. A committee's debts are context for its page, never an amount to add to a receipt or a
-- spending total.
--
-- source_record_id is made from the debt's key: an MD5 of it, so that it is the same on every
-- build, where DuckDB's `hash` is not promised stable across releases. The record is found by
-- position, which every format whose records are read (8.0 to 8.4: `FIRST_TARGET_FORMAT`) keeps:
-- SD 3 transaction id, 4 entity type, 5 to 7 creditor, 16 purpose, 20 balance at close. A test
-- holds the positions to FEC's list.
CREATE TABLE debt AS
WITH listed AS (
    SELECT
        f.committee_id,
        f.source_record_id AS filing,
        f.coverage_end,
        upper(trim(t.c3)) AS tran_id,
        upper(trim(t.c4)) AS entity_type,
        nullif(
            upper(
                trim(
                    coalesce(
                        nullif(trim(t.c5), ''),
                        concat_ws(', ', nullif(trim(t.c6), ''), nullif(trim(t.c7), ''))
                    )
                )
            ),
            ''
        ) AS creditor_name,
        nullif(upper(trim(t.c16)), '') AS purpose,
        try_cast(nullif(trim(t.c20), '') AS DECIMAL(16, 2)) AS balance
    FROM electronic_target AS t
    JOIN electronic_filing AS e ON e.filing = t.filing AND e.day = t.day
    JOIN raw_filing AS f ON f.source_record_id = t.filing
    WHERE f.counted AND f.committee_id IS NOT NULL AND t.record_type = 'SD'
        AND NOT regexp_full_match(upper(trim(t.form_type)), 'SD/?(9|11)')
),
keyed AS (
    SELECT
        *,
        concat_ws('|', committee_id, coalesce(creditor_name, ''), coalesce(purpose, '')) AS item_key
    FROM listed
),
latest AS (
    SELECT
        *,
        CAST(sum(balance) OVER (PARTITION BY item_key, filing) AS DECIMAL(16, 2)) AS report_balance
    FROM keyed
    QUALIFY row_number() OVER (
        PARTITION BY item_key ORDER BY coverage_end DESC NULLS LAST, filing DESC, tran_id
    ) = 1
),
summary AS (
    SELECT item_key, count(DISTINCT filing) AS reports
    FROM keyed
    GROUP BY item_key
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'fec' AS source,
    CAST(md5_number_lower(latest.item_key) % 9000000000000000000 AS BIGINT) AS source_record_id,
    'US' AS jurisdiction,
    latest.committee_id,
    latest.creditor_name,
    latest.entity_type AS creditor_entity_type,
    latest.purpose,
    latest.report_balance AS balance,
    latest.coverage_end AS balance_as_of,
    CAST(summary.reports AS INTEGER) AS reports,
    latest.filing AS file_num
FROM latest
JOIN summary USING (item_key);
