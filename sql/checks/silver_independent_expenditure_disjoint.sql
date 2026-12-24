-- check: schema
-- No row of independent_expenditure is also a contribution, a committee transfer or an
-- organization receipt (NEU-2057): spending for or against a candidate is never money given to one.
-- Its source_record_id is text (NEU-2165): digits for a row with a numbered source record, as a
-- `pas2` row's SUB_ID is; a 24/48-hour row's `<file_num>:<tran_id>` is no number and in none of the
-- three.
WITH spending AS (
    SELECT TRY_CAST(source_record_id AS UBIGINT) AS record_id
    FROM independent_expenditure
)
SELECT record_id AS source_record_id, 'contribution' AS also_in
FROM spending
WHERE record_id IN (SELECT source_record_id FROM contribution)
UNION ALL
SELECT record_id, 'committee_transfer'
FROM spending
WHERE record_id IN (SELECT source_record_id FROM committee_transfer)
UNION ALL
SELECT record_id, 'organization_receipt'
FROM spending
WHERE record_id IN (SELECT source_record_id FROM organization_receipt);
