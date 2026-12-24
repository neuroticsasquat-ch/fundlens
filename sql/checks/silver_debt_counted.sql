-- check: federal
-- Every debt is listed by a counted filing of its committee (every-FEC-dollar spec §9, NEU-3155):
-- the filing whose balance the row carries is in `raw_filing`, counted, and the committee's.
SELECT debt.committee_id, debt.creditor_name, debt.file_num
FROM debt
LEFT JOIN raw_filing ON raw_filing.source_record_id = debt.file_num
WHERE raw_filing.counted IS NOT TRUE OR raw_filing.committee_id IS DISTINCT FROM debt.committee_id;
