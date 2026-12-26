-- No receipt comes from a report or item that repeats another's (state foundation spec §5, §11): a
-- late contribution report (61), a report that itemizes others' items (63, 65, 66, 80, 90), a bank
-- report (70, 71, 72) or a sub-item (312, 318, 351, 354, 951, 952). Nor from a lump of many givers' (210, 220, 420), which
-- is no one's gift.
WITH counted AS (
    SELECT source_record_id, 'contribution' AS in_table FROM contribution
    UNION ALL
    SELECT source_record_id, 'committee_transfer' FROM committee_transfer
    UNION ALL
    SELECT source_record_id, 'organization_receipt' FROM organization_receipt
),
uncounted AS (
    SELECT
        CAST(item.Item_ID AS UBIGINT) AS source_record_id,
        report.Report_Type_ID AS report_type,
        item.Record_Type_ID AS record_type
    FROM ocpf_item AS item
    JOIN ocpf_report AS report ON report.Report_ID = item.Report_ID
    WHERE report.Report_Type_ID IN ('61', '63', '65', '66', '70', '71', '72', '80', '90')
        OR item.Record_Type_ID IN (
            '312', '318', '351', '354', '951', '952', '210', '220', '420'
        )
)
SELECT counted.in_table, source_record_id, uncounted.report_type, uncounted.record_type
FROM counted
JOIN uncounted USING (source_record_id);
