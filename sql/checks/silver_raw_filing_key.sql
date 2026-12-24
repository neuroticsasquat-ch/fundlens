-- check: schema
-- raw_filing's key (cycle, source, source_record_id) is never null and never repeated (NEU-3153):
-- the filing's FEC file number, which `electronic_filing` holds once however many day zips list it.
SELECT cycle, source, source_record_id, count(*) AS copies
FROM raw_filing
GROUP BY cycle, source, source_record_id
HAVING source_record_id IS NULL OR count(*) > 1;
