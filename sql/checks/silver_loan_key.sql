-- check: schema
-- loan's key (cycle, source, source_record_id) is never null and never repeated (NEU-3154): the id
-- is made from the loan's committee, lender, date incurred and original amount, so two rows
-- with one id are one loan counted twice.
SELECT cycle, source, source_record_id, count(*) AS copies
FROM loan
GROUP BY cycle, source, source_record_id
HAVING source_record_id IS NULL OR count(*) > 1;
