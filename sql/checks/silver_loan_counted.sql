-- check: federal
-- Every loan is listed by a counted filing of its committee (every-FEC-dollar spec §9, NEU-3154):
-- the filing whose balance the row carries is in `raw_filing`, counted, and the committee's.
SELECT loan.committee_id, loan.lender_name, loan.file_num
FROM loan
LEFT JOIN raw_filing ON raw_filing.source_record_id = loan.file_num
WHERE raw_filing.counted IS NOT TRUE OR raw_filing.committee_id IS DISTINCT FROM loan.committee_id;
