-- No payment comes from an item or report that repeats another's (state foundation spec §5, §11;
-- NEU-3143): a sub-item (312, 318, 351, 354, 951, 952), whose parent counts; a report that holds
-- only those (63, 65, 66, 80, 90); an account's own report (11, 12, 14), whose bank reports hold its
-- whole spending; a deposit (60), late contribution (61) or external activity (13) report.
SELECT
    operating_expenditure.source_record_id,
    report.Report_Type_ID AS report_type,
    item.Record_Type_ID AS record_type
FROM ocpf_item AS item
JOIN ocpf_report AS report ON report.Report_ID = item.Report_ID
JOIN operating_expenditure
    ON operating_expenditure.source_record_id = CAST(item.Item_ID AS UBIGINT)
WHERE item.Record_Type_ID IN ('312', '318', '351', '354', '951', '952')
    OR report.Report_Type_ID IN (
        '11', '12', '13', '14', '60', '61', '63', '65', '66', '80', '90'
    );
