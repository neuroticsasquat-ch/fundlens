-- check: schema
-- bundler's key (cycle, source, source_record_id) is never null and never repeated (NEU-3156): the
-- id is made from the line's filing, transaction id and place on the filing, so two rows with one
-- id are one line counted twice.
SELECT cycle, source, source_record_id, count(*) AS copies
FROM bundler
GROUP BY cycle, source, source_record_id
HAVING source_record_id IS NULL OR count(*) > 1;
