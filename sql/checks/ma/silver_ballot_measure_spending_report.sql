-- The payments of a report on a ballot measure add up to the expenditure total it
-- gives (state foundation spec §7): past that, a kind of item is lost or a liability counted as paid.
SELECT
    report.Misc_Report_ID,
    report.Filing_Entity,
    coalesce(CAST(report.Expenditure_Total AS DECIMAL(14, 2)), 0) AS reported,
    coalesce(paid.amount, 0) AS counted
FROM measure_report AS report
LEFT JOIN (
    SELECT file_num, sum(amount) AS amount
    FROM ballot_measure_spending
    GROUP BY file_num
) AS paid ON paid.file_num = CAST(report.Misc_Report_ID AS BIGINT)
WHERE reported <> counted;
