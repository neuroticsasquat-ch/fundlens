-- check: schema
-- Every committee_transfer side is a receipt or a disbursement: gold reads no other value, so a row
-- with none or another would drop out of every total.
SELECT source_record_id, side
FROM committee_transfer
WHERE side IS NULL OR side NOT IN ('receipt', 'disbursement');
