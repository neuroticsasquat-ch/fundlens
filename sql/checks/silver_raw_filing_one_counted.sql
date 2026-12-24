-- check: federal
-- At most one raw filing counts per amendment chain, and per committee, report form and coverage
-- end of the Form 3, 3X and 3P reports (NEU-3153, ADR-0018): counting two adds a report twice.
SELECT 'chain' AS rule, any_value(committee_id), CAST(chain_root_file_num AS VARCHAR) AS detail, count(*) AS counted
FROM raw_filing
WHERE counted
GROUP BY chain_root_file_num
HAVING count(*) > 1
UNION ALL
SELECT 'coverage end', committee_id, CAST(coverage_end AS VARCHAR), count(*)
FROM raw_filing
WHERE
    counted
    AND committee_id IS NOT NULL
    AND coverage_end IS NOT NULL
    AND regexp_replace(upper(form), '[NAT]$', '') IN ('F3', 'F3X', 'F3P')
GROUP BY committee_id, regexp_replace(upper(form), '[NAT]$', ''), coverage_end
HAVING count(*) > 1;
