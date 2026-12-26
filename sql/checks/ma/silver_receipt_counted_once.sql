-- An item is in one receipt table at most (state foundation spec §5, §11): two would count its
-- money twice.
SELECT source_record_id, string_agg(in_table, ', ' ORDER BY in_table) AS in_tables
FROM (
    SELECT source_record_id, 'contribution' AS in_table FROM contribution
    UNION ALL
    SELECT source_record_id, 'committee_transfer' FROM committee_transfer
    UNION ALL
    SELECT source_record_id, 'organization_receipt' FROM organization_receipt
)
GROUP BY source_record_id
HAVING count(*) > 1;
