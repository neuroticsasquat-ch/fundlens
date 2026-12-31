-- reported_total (state foundation spec §5): each committee's totals for the cycle as its own
-- reports give them, one row per filer with a report whose totals count.
--
-- `reported`, which silver_reported_total_receipts.sql reads too, is those reports, chosen so that
-- no two cover the same money:
--
--   year_end   an account's year-end (11), dissolution (12) and transition-out (14) reports, and
--              an independent expenditure PAC's year-end (36) and dissolution (37)
--   bank       bank reports (70, 71, 72), a month or half of one each
--   periodic   every other, whose periods follow one another: initial (10, 40), transition-in (15),
--              ballot question (41-49), pre-primary to year-end of a filer with no such account
--              (50-52), segregated funds' (62), and an independent expenditure PAC's 7-day and
--              24-hour reports (64)
--
-- A year_end report's totals hold those of the bank and 64 reports of its period, so one of those
-- counts only where no year_end report of its filer's year overlaps it: in a year not closed yet,
-- and in the months before an account's first year_end report begins or after its last ends, whose
-- money that report leaves out.
--
-- Two overlaps are left, as filed. An old account's balance on a transition-in report (15) can be
-- paid into the new account as a receipt (5 filers and $15,521.18 in the 2024 cycle), and a
-- dissolution report can begin before the last year_end report ends (one filer, $2,292, in 2026's).
--
-- Never read: deposit reports (60), whose money the bank's hold; late contribution reports (61);
-- the reports that itemize others' items (63, 65, 66, 80, 90), which have no totals; and external
-- activity reports (13), money outside the account that is later paid into it.
CREATE TEMP TABLE reported AS
WITH filed AS (
    SELECT
        CPF_ID,
        Report_Year,
        CASE
            WHEN Report_Type_ID IN ('11', '12', '14', '36', '37') THEN 'year_end'
            WHEN Report_Type_ID IN ('70', '71', '72') THEN 'bank'
            ELSE 'periodic'
        END AS kind,
        Report_Type_ID IN ('70', '71', '72', '64') AS gives_way,
        CAST(try_strptime(Start_Date, '%m/%d/%Y') AS DATE) AS period_start,
        CAST(try_strptime(End_Date, '%m/%d/%Y') AS DATE) AS period_end,
        CAST(Receipts_Total AS DECIMAL(14, 2)) AS receipts,
        -- A segregated fund's report lists receipts alone, and gives its spending as 0
        CASE WHEN Report_Type_ID <> '62' THEN CAST(Expenditures_Total AS DECIMAL(14, 2)) END
            AS disbursements,
        CAST(End_Balance AS DECIMAL(14, 2)) AS end_balance,
        -- A 64's are those of its days, not what the committee owes
        CASE WHEN Report_Type_ID <> '64' THEN CAST(Liabilities_Itemized_Total AS DECIMAL(14, 2)) END
            AS liabilities
    FROM ocpf_report
    WHERE Report_Type_ID NOT IN ('13', '60', '61', '63', '65', '66', '80', '90')
)
SELECT *
FROM filed
WHERE NOT gives_way
    OR NOT EXISTS (
        SELECT 1
        FROM filed AS year_end
        WHERE year_end.kind = 'year_end'
            AND year_end.CPF_ID = filed.CPF_ID
            AND year_end.Report_Year = filed.Report_Year
            AND year_end.period_start <= filed.period_end
            AND year_end.period_end >= filed.period_start
    );

-- What each report itemizes that no gift table holds, or not as such, by report; `counted_report`
-- reads it too. An account's year_end and bank reports itemize no receipts: its deposit reports do, each
-- dated the day of the deposit (End_Date).
--
--   unitemized       the report's unitemized total and its lumps of many givers' gifts (210, 220).
--                    An account's year-end report gives its whole receipts as unitemized, so
--                    that total is not read.
--   candidate_loans  the candidate's loans (206), which `contribution` holds as self-funding. Those
--                    on an external activity report (13) are among them: the account receives the
--                    money later, as a transfer and not as a loan.
--   other            interest and other receipts (204, 205), savings moved in (207) and returned
--                    fees (212): receipts, and no gift.
--   card_fees        what a card processor kept (319) of a deposit report's gifts: the report gives
--                    the whole gift, and the bank only what reached the account.
CREATE TEMP TABLE itemized AS
WITH item AS (
    SELECT
        Report_ID,
        sum(CAST(Amount AS DECIMAL(14, 2))) FILTER (Record_Type_ID IN ('210', '220')) AS lump,
        sum(CAST(Amount AS DECIMAL(14, 2))) FILTER (Record_Type_ID = '206') AS candidate_loans,
        sum(CAST(Amount AS DECIMAL(14, 2)))
            FILTER (Record_Type_ID IN ('204', '205', '207', '212')) AS other,
        sum(CAST(Amount AS DECIMAL(14, 2))) FILTER (Record_Type_ID = '319') AS card_fees
    FROM ocpf_item
    GROUP BY Report_ID
)
SELECT
    report.CPF_ID,
    report.Report_ID,
    report.Report_Type_ID,
    CAST(try_strptime(report.End_Date, '%m/%d/%Y') AS DATE) AS period_end,
    CASE
        WHEN report.Report_Type_ID IN ('11', '12', '14') THEN 0
        ELSE coalesce(CAST(report.Receipts_Unitemized_Total AS DECIMAL(14, 2)), 0)
    END + coalesce(item.lump, 0) AS unitemized,
    coalesce(item.candidate_loans, 0) AS candidate_loans,
    coalesce(item.other, 0) AS other,
    CASE WHEN report.Report_Type_ID = '60' THEN coalesce(item.card_fees, 0) ELSE 0 END AS card_fees
FROM ocpf_report AS report
LEFT JOIN item ON item.Report_ID = report.Report_ID
WHERE report.Report_Type_ID NOT IN ('61', '63', '65', '66', '70', '71', '72', '80', '90');

-- The receipts this build counts on each report, for the checks that hold them to what OCPF reports
-- (silver_reported_total_receipts.sql, silver_ballot_measure_committee_receipts.sql): what
-- `contribution`, `committee_transfer` and `organization_receipt` hold, the unitemized money and the
-- receipts that are no gift, less card fees. Gifts in kind (4xx) and what a candidate paid out of
-- pocket (332) never reach an account, so no total holds them. Nor does it hold what an external
-- activity report (13) lists until that is paid in, as another receipt.
CREATE TEMP TABLE counted_report AS
WITH counted_item AS (
    SELECT source_record_id, amount
    FROM contribution
    WHERE transaction_type NOT IN ('401', '332')
    UNION ALL
    SELECT source_record_id, amount FROM committee_transfer WHERE transaction_type <> '402'
    UNION ALL
    SELECT source_record_id, amount
    FROM organization_receipt
    WHERE transaction_type NOT IN ('402', '403', '405')
),
gift AS (
    SELECT item.Report_ID, sum(counted_item.amount) AS amount
    FROM ocpf_item AS item
    JOIN counted_item ON counted_item.source_record_id = CAST(item.Item_ID AS UBIGINT)
    GROUP BY item.Report_ID
)
SELECT
    itemized.CPF_ID,
    itemized.Report_Type_ID,
    itemized.period_end,
    coalesce(gift.amount, 0) + itemized.unitemized + itemized.other - itemized.card_fees
        AS receipts
FROM itemized
LEFT JOIN gift ON gift.Report_ID = itemized.Report_ID
WHERE itemized.Report_Type_ID <> '13';

-- Balances and debts are those of the reports that begin and end the period: several, summed, when
-- an account moves between banks. Null where those give none: a bank report and a 64 say nothing of
-- what is owed, and a 64 no balance. Opening cash is worked back from the closing balance, since
-- a year-end report repeats that as its opening one (2,498 of 2,999 in the 2024 cycle).
-- Unitemized money and a candidate's loans are those of the same period: a deposit after the last
-- bank report waits for the next one. OCPF's reports split receipts no further, and list a loan of
-- anyone else's as a gift.
CREATE TABLE reported_total AS
WITH placed AS (
    SELECT
        *,
        period_end = min(period_end) OVER filer AS is_first,
        period_end = max(period_end) OVER filer AS is_last
    FROM reported
    WINDOW filer AS (PARTITION BY CPF_ID)
),
total AS (
    SELECT
        CPF_ID,
        string_agg(DISTINCT kind, '+' ORDER BY kind DESC) AS kinds,
        min(period_start) FILTER (is_first) AS period_start,
        max(period_end) AS period_end,
        sum(receipts) AS receipts,
        sum(disbursements) AS disbursements,
        sum(end_balance - receipts + disbursements) FILTER (is_first) AS cash_on_hand_start,
        sum(end_balance) FILTER (is_last) AS cash_on_hand_end,
        sum(liabilities) FILTER (is_last) AS debts_owed_by
    FROM placed
    GROUP BY CPF_ID
),
part AS (
    SELECT
        total.CPF_ID,
        sum(itemized.unitemized) AS unitemized,
        sum(itemized.candidate_loans) AS candidate_loans
    FROM itemized
    JOIN total ON total.CPF_ID = itemized.CPF_ID AND itemized.period_end <= total.period_end
    GROUP BY total.CPF_ID
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    '{jurisdiction}' AS jurisdiction,
    total.kinds AS source_file,
    '{jurisdiction}-' || total.CPF_ID AS committee_id,
    total.period_start,
    total.period_end,
    CAST(total.receipts AS DECIMAL(14, 2)) AS receipts,
    CAST(total.disbursements AS DECIMAL(14, 2)) AS disbursements,
    CAST(total.cash_on_hand_start AS DECIMAL(14, 2)) AS cash_on_hand_start,
    CAST(total.cash_on_hand_end AS DECIMAL(14, 2)) AS cash_on_hand_end,
    CAST(total.debts_owed_by AS DECIMAL(14, 2)) AS debts_owed_by,
    NULL::DECIMAL(14, 2) AS debts_owed_to,
    NULL::DECIMAL(14, 2) AS individual_itemized,
    CAST(coalesce(part.unitemized, 0) AS DECIMAL(14, 2)) AS individual_unitemized,
    NULL::DECIMAL(14, 2) AS individual_total,
    NULL::DECIMAL(14, 2) AS individual_refunds,
    NULL::DECIMAL(14, 2) AS party_contributions,
    NULL::DECIMAL(14, 2) AS other_committee_contributions,
    NULL::DECIMAL(14, 2) AS candidate_contributions,
    CAST(coalesce(part.candidate_loans, 0) AS DECIMAL(14, 2)) AS candidate_loans,
    NULL::DECIMAL(14, 2) AS other_loans,
    NULL::DECIMAL(14, 2) AS candidate_loan_repayments,
    NULL::DECIMAL(14, 2) AS other_loan_repayments,
    NULL::DECIMAL(14, 2) AS transfers_in,
    NULL::DECIMAL(14, 2) AS transfers_out,
    NULL::DECIMAL(14, 2) AS independent_expenditures,
    NULL::DECIMAL(14, 2) AS party_coordinated,
    NULL::DECIMAL(14, 2) AS operating_expenditures,
    NULL::DECIMAL(14, 2) AS federal_funds
FROM total
LEFT JOIN part ON part.CPF_ID = total.CPF_ID;
