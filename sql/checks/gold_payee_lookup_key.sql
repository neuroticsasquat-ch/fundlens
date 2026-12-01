-- payee_lookup holds exactly the groups it should (every-FEC-dollar spec §5.4, §5.5, ADR-0013): no
-- key with a page, no group netting to $0 or less, and every group of silver's payee rows, by
-- payee key, cycle and paying committee, that nets above $0 and whose key has no page. So every
-- payee key is in payee or payee_lookup, unless every one of its groups nets to $0 or less.
SELECT DISTINCT payee_key, NULL AS cycle, NULL AS committee_id, 'has a page' AS problem
FROM payee_lookup
SEMI JOIN payee USING (payee_key)
UNION ALL
SELECT payee_key, cycle, committee_id, 'nets to $0 or less'
FROM payee_lookup
WHERE amount <= 0
UNION ALL
SELECT payee_key, cycle, committee_id, 'missing'
FROM (
    SELECT payee_key, cycle, committee_id
    FROM silver.operating_expenditure
    WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind
    GROUP BY payee_key, cycle, committee_id
    HAVING sum(coalesce(amount, 0)) > 0
) AS grouped
ANTI JOIN payee USING (payee_key)
ANTI JOIN payee_lookup USING (payee_key, cycle, committee_id);
