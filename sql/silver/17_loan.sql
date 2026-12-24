-- loan (every-FEC-dollar spec §9, ADR-0018, NEU-3154): one row per loan a committee's counted
-- filings list on Schedule C, at its latest balance, from the Schedule C records of the raw
-- filings (`electronic_target`, read by `fec.raw_filings`). The bulk files hold only a loan's
-- receipt (types 16C to 16R in `oth`), with no lender's terms and no balance.
--
-- Every report restates the loans still owed, so Schedule C's rows are not loans: 2024's 59,829 rows
-- of counted filings are 10,313 loans, $1.07B lent and $719M still owed at their latest balance,
-- and summing the rows overstates them 5.6 times (docs/spikes/raw-electronic-filings.md Q5b). A
-- loan is the committee's, its lender's name, the date it was incurred and the amount it was
-- lent, the key Q5b counted loans by: the lender as filed (the organization's name, else
-- 'LAST, FIRST'), in capitals, so a change of case or of spacing at the edge of the name is not a
-- second loan. The rest of the loan is what its latest counted report lists: the one with the
-- latest coverage end, then the higher filing number. Only a counted filing is read
-- (`raw_filing.counted`, R1: the latest of its amendment chain), so a loan an amendment dropped
-- from its report is no loan of that report.
--
-- Schedule C also lists the loans a committee made to others, which are owed to it: line 9
-- (`SC/9`), or line 11 on a Form 3P. Only what the committee owes is its loan, so those records are
-- left out (NEU-3336); without that the borrower is shown as the lender. The figures from Q5b
-- here and below counted both lines.
--
-- A loan outstanding for several cycles has a row in each, at its balance on the last report of
-- that cycle that lists it: a cycle's page shows what was owed at its close. `reports` is how many
-- counted filings of the cycle list it.
--
-- A loan's receipt is already in the reported totals and in `oth` (16C and the like): the table
-- is the loan's terms and balance, never an amount to add to any receipt total.
--
-- The lender is a candidate's own money when the filing says so: the entity type CAN, or the
-- personal-funds box ticked, on any report of the loan (`is_candidate_loan`; Q5b: 9,384 of 2024's
-- 10,313 loans, $828M lent). Schedule C-1 (the lending institution's terms) and C-2 (the
-- guarantors) name their loan by its transaction id on the same filing. A report restates a loan's
-- C line but seldom its C-1 and C-2 (2024's counted filings hold 74 C-1 and 211 C-2 records
-- beside 59,829 C lines, Q5a), so a loan's collateral, whether others are liable, and its
-- guarantors are those of the latest counted report that lists them, not of the report that gives
-- the balance.
--
-- source_record_id is made from the loan's key: an MD5 of it, so that it is the same on every
-- build, where DuckDB's `hash` is not promised stable across releases. The record types are
-- found by position, which every format whose records are read (8.0 to 8.4:
-- `FIRST_TARGET_FORMAT`) keeps: SC 3 transaction id, 5 entity type, 6 to 8 lender, 19 original
-- amount, 20 paid to date, 21 balance,
-- 22 incurred, 23 due, 24 rate, 25 secured, 26 personal funds, 27 lender committee, 28 lender
-- candidate; SC1 4 back reference, 19 others liable, 20 collateral, 21 its description; SC2 4 back
-- reference, 5 and 6 guarantor last and first name, 17 amount guaranteed. A test holds the
-- positions to FEC's list.
CREATE TABLE loan AS
WITH listed AS (
    SELECT
        f.committee_id,
        f.source_record_id AS filing,
        f.coverage_end,
        upper(trim(t.c3)) AS tran_id,
        upper(trim(t.c5)) AS entity_type,
        nullif(
            upper(
                trim(
                    coalesce(
                        nullif(trim(t.c6), ''),
                        concat_ws(', ', nullif(trim(t.c7), ''), nullif(trim(t.c8), ''))
                    )
                )
            ),
            ''
        ) AS lender_name,
        nullif(trim(t.c27), '') AS lender_committee_id,
        nullif(trim(t.c28), '') AS lender_candidate_id,
        try_cast(nullif(trim(t.c19), '') AS DECIMAL(16, 2)) AS original_amount,
        try_cast(nullif(trim(t.c20), '') AS DECIMAL(16, 2)) AS payments_to_date,
        try_cast(nullif(trim(t.c21), '') AS DECIMAL(16, 2)) AS balance,
        CAST(try_strptime(trim(t.c22), ['%Y%m%d', '%m/%d/%Y']) AS DATE) AS incurred_date,
        CAST(try_strptime(trim(t.c23), ['%Y%m%d', '%m/%d/%Y']) AS DATE) AS due_date,
        nullif(trim(t.c24), '') AS interest_rate,
        CASE upper(trim(t.c25)) WHEN 'Y' THEN true WHEN 'N' THEN false END AS is_secured,
        coalesce(upper(trim(t.c26)) = 'Y', false) AS personal_funds
    FROM electronic_target AS t
    JOIN electronic_filing AS e ON e.filing = t.filing AND e.day = t.day
    JOIN raw_filing AS f ON f.source_record_id = t.filing
    WHERE f.counted AND f.committee_id IS NOT NULL AND t.record_type = 'SC'
        AND NOT regexp_full_match(upper(trim(t.form_type)), 'SC/?(9|11)')
),
keyed AS (
    SELECT
        *,
        concat_ws(
            '|',
            committee_id,
            coalesce(lender_name, ''),
            coalesce(CAST(incurred_date AS VARCHAR), ''),
            coalesce(CAST(original_amount AS VARCHAR), '')
        ) AS item_key
    FROM listed
),
latest AS (
    SELECT *
    FROM keyed
    QUALIFY row_number() OVER (
        PARTITION BY item_key ORDER BY coverage_end DESC NULLS LAST, filing DESC, tran_id
    ) = 1
),
summary AS (
    SELECT
        item_key,
        count(DISTINCT filing) AS reports,
        bool_or(coalesce(entity_type = 'CAN', false) OR personal_funds) AS is_candidate_loan
    FROM keyed
    GROUP BY item_key
),
terms_filed AS (
    -- Schedule C-1: the lending institution's terms, one per loan of a filing.
    SELECT
        t.filing,
        upper(trim(t.c4)) AS tran_id,
        CASE upper(trim(t.c19)) WHEN 'Y' THEN true WHEN 'N' THEN false END AS others_liable,
        nullif(trim(t.c21), '') AS collateral
    FROM electronic_target AS t
    JOIN electronic_filing AS e ON e.filing = t.filing AND e.day = t.day
    JOIN raw_filing AS f ON f.source_record_id = t.filing
    WHERE f.counted AND t.record_type = 'SC1' AND nullif(trim(t.c4), '') IS NOT NULL
    QUALIFY row_number() OVER (PARTITION BY t.filing, upper(trim(t.c4)) ORDER BY t.c3) = 1
),
terms AS (
    -- The loan's terms from the latest counted report that has any.
    SELECT keyed.item_key, terms_filed.others_liable, terms_filed.collateral
    FROM terms_filed
    JOIN keyed ON keyed.filing = terms_filed.filing AND keyed.tran_id = terms_filed.tran_id
    QUALIFY row_number() OVER (
        PARTITION BY keyed.item_key
        ORDER BY keyed.coverage_end DESC NULLS LAST, keyed.filing DESC, keyed.tran_id
    ) = 1
),
guarantor_filed AS (
    -- Schedule C-2: each guarantor of a loan of a filing, with what they guaranteed.
    SELECT
        t.filing,
        upper(trim(t.c4)) AS tran_id,
        string_agg(
            DISTINCT concat_ws(', ', nullif(trim(t.c5), ''), nullif(trim(t.c6), '')), '; '
            ORDER BY concat_ws(', ', nullif(trim(t.c5), ''), nullif(trim(t.c6), ''))
        ) AS names,
        sum(try_cast(nullif(trim(t.c17), '') AS DECIMAL(16, 2))) AS amount
    FROM electronic_target AS t
    JOIN electronic_filing AS e ON e.filing = t.filing AND e.day = t.day
    JOIN raw_filing AS f ON f.source_record_id = t.filing
    WHERE f.counted AND t.record_type = 'SC2' AND nullif(trim(t.c4), '') IS NOT NULL
    GROUP BY t.filing, upper(trim(t.c4))
),
guarantor AS (
    -- The loan's guarantors from the latest counted report that names any.
    SELECT keyed.item_key, guarantor_filed.names, guarantor_filed.amount
    FROM guarantor_filed
    JOIN keyed ON keyed.filing = guarantor_filed.filing AND keyed.tran_id = guarantor_filed.tran_id
    QUALIFY row_number() OVER (
        PARTITION BY keyed.item_key
        ORDER BY keyed.coverage_end DESC NULLS LAST, keyed.filing DESC, keyed.tran_id
    ) = 1
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'fec' AS source,
    CAST(md5_number_lower(latest.item_key) % 9000000000000000000 AS BIGINT) AS source_record_id,
    'US' AS jurisdiction,
    latest.committee_id,
    latest.lender_name,
    latest.entity_type AS lender_entity_type,
    latest.lender_committee_id,
    latest.lender_candidate_id,
    summary.is_candidate_loan,
    latest.original_amount,
    latest.payments_to_date,
    latest.balance,
    latest.coverage_end AS balance_as_of,
    latest.incurred_date,
    latest.due_date,
    latest.interest_rate,
    latest.is_secured,
    terms.collateral,
    terms.others_liable,
    guarantor.names AS guarantors,
    guarantor.amount AS guaranteed_amount,
    CAST(summary.reports AS INTEGER) AS reports,
    latest.filing AS file_num
FROM latest
JOIN summary USING (item_key)
LEFT JOIN terms USING (item_key)
LEFT JOIN guarantor USING (item_key);
