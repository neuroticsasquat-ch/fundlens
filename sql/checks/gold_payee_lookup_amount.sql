-- Every payee_lookup row's amount is its committee's net payee rows to that key in silver in that
-- cycle, and its payment_count those rows (every-FEC-dollar spec §5.4, §5.5: counted, with a key,
-- no in-kind outlay; a row filed with no amount is $0). Its candidate_id, where it has one, is a
-- candidate those rows are credited to: NULL only when none is.
SELECT listed.payee_key, listed.cycle, listed.committee_id, listed.candidate_id, listed.amount,
    paid.amount AS silver_amount, listed.payment_count, paid.payments AS silver_payments
FROM payee_lookup AS listed
LEFT JOIN (
    SELECT cycle, committee_id, payee_key, sum(coalesce(amount, 0)) AS amount, count(*) AS payments,
        list(DISTINCT candidate_id) FILTER (WHERE candidate_id IS NOT NULL) AS candidates
    FROM silver.operating_expenditure
    WHERE counted AND payee_key IS NOT NULL AND NOT is_in_kind
    GROUP BY cycle, committee_id, payee_key
) AS paid USING (cycle, committee_id, payee_key)
WHERE paid.amount IS DISTINCT FROM listed.amount
    OR paid.payments IS DISTINCT FROM listed.payment_count
    OR (listed.candidate_id IS NULL AND len(coalesce(paid.candidates, [])) > 0)
    OR (
        listed.candidate_id IS NOT NULL
        AND NOT list_contains(coalesce(paid.candidates, []), listed.candidate_id)
    );
