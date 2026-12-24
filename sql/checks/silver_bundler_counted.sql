-- check: federal
-- Every bundler is named by a counted filing of its committee (every-FEC-dollar spec §9, NEU-3156):
-- the filing the row comes from is in `raw_filing`, counted, and the committee's.
SELECT bundler.committee_id, bundler.bundler_name, bundler.file_num
FROM bundler
LEFT JOIN raw_filing ON raw_filing.source_record_id = bundler.file_num
WHERE raw_filing.counted IS NOT TRUE OR raw_filing.committee_id IS DISTINCT FROM bundler.committee_id;
