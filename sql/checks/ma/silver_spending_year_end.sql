-- An account's bank payments are its year's spending (state foundation spec §11, NEU-3143): within
-- $1 of its year-end report's (11) total at 95% of accounts or more. Fewer, and a kind of payment is
-- lost or read twice. A few differ in their own filing: 12 of 1,181 in 2024.
--
-- The payments are counted or not: the report's total holds the committee's own money moved and its
-- independent expenditures too.
--
-- A year is judged once a bank report ends on or after its year-end report does. In January an
-- account can file before its bank reports December, and would differ only by that month. An account
-- that reports no spending and has no payment says nothing, so is not judged: one in seven are such,
-- and would hide the rest. One that reports spending and has no payment is. With no account to judge,
-- the build passes.
WITH year_end AS (
    SELECT
        CPF_ID,
        Report_Year,
        CAST(Expenditures_Total AS DECIMAL(14, 2)) AS spent,
        CAST(try_strptime(End_Date, '%m/%d/%Y') AS DATE) AS period_end
    FROM ocpf_report
    WHERE Report_Type_ID = '11'
),
bank_through AS (
    SELECT CPF_ID, max(CAST(try_strptime(End_Date, '%m/%d/%Y') AS DATE)) AS period_end
    FROM ocpf_report
    WHERE Report_Type_ID IN ('70', '71', '72')
    GROUP BY CPF_ID
),
bank AS (
    SELECT report.CPF_ID, report.Report_Year, sum(operating_expenditure.amount) AS paid
    FROM operating_expenditure
    JOIN ocpf_report AS report
        ON CAST(report.Report_ID AS BIGINT) = operating_expenditure.file_num
    WHERE operating_expenditure.report_type IN ('70', '71', '72')
    GROUP BY report.CPF_ID, report.Report_Year
),
judged AS (
    SELECT
        abs(coalesce(bank.paid, 0) - coalesce(year_end.spent, 0)) <= 1 AS is_within
    FROM year_end
    JOIN bank_through
        ON bank_through.CPF_ID = year_end.CPF_ID
        AND bank_through.period_end >= year_end.period_end
    LEFT JOIN bank
        ON bank.CPF_ID = year_end.CPF_ID AND bank.Report_Year = year_end.Report_Year
    WHERE coalesce(bank.paid, 0) <> 0 OR coalesce(year_end.spent, 0) <> 0
)
SELECT count(*) AS account_years, count(*) FILTER (is_within) AS within_1_dollar
FROM judged
HAVING count(*) FILTER (is_within) < 0.95 * count(*);
