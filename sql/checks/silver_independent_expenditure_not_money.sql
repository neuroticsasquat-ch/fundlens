-- check: federal
-- No contribution is typed as an independent expenditure or any other row of
-- independent_expenditure (NEU-2057); silver_independent_expenditure_disjoint.sql holds that no
-- row is in both. `oth` repeats every `pas2` row under its SUB_ID (NEU-2070), so a row read from
-- the wrong file would be typed so.
SELECT source_record_id, 'contribution typed ' || transaction_type AS also_in
FROM contribution
WHERE transaction_type IN ('24A', '24E', '24C', '24F', '24N');
