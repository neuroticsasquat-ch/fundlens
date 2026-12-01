-- payee_lookup (every-FEC-dollar spec §5.4, §5.5, ADR-0013): every payee key with no page, its
-- payee rows (payee_row, 22_payee.sql) grouped by cycle and paying committee, net as filed. The
-- keys are those payee_page leaves out: a person's, or one `fec/payee_no_page.csv` names. It
-- serves the payee lookup, which finds them by name across committees; a key with a page is
-- already in site search, so it is not here. A group netting to $0 or less is left out, as
-- committee_top_payee leaves such a key out. One row per payment is the committee's itemized
-- list, read from silver (ADR-0006); no ZIP and no street (ADR-0013).
--
-- candidate_id follows payee_top_payer's rule: the candidate the group's rows are credited to,
-- the one with more of the amount where a handoff gives two, then the first in order; NULL when
-- no row is credited to one. name, city and state are each chosen on their own: the group's value
-- with the most payee dollars, then the first in order. UNPIVOT leaves out NULLs, so a column is
-- NULL only when no row of the group reports it. payment_count is the group's payee rows.
CREATE TABLE payee_lookup AS
WITH no_page AS (
    SELECT *
    FROM payee_row
    ANTI JOIN payee_page USING (payee_key)
),
grouped AS (
    SELECT payee_key, cycle, committee_id, sum(amount) AS amount, count(*) AS payment_count
    FROM no_page
    GROUP BY payee_key, cycle, committee_id
    HAVING sum(amount) > 0
),
credited AS (
    SELECT payee_key, cycle, committee_id, candidate_id
    FROM no_page
    WHERE candidate_id IS NOT NULL
    GROUP BY payee_key, cycle, committee_id, candidate_id
    QUALIFY row_number() OVER (
        PARTITION BY payee_key, cycle, committee_id ORDER BY sum(amount) DESC, candidate_id
    ) = 1
),
display AS (
    SELECT
        payee_key,
        cycle,
        committee_id,
        max(value) FILTER (WHERE field = 'payee_name') AS name,
        max(value) FILTER (WHERE field = 'payee_city') AS city,
        max(value) FILTER (WHERE field = 'payee_state') AS state
    FROM (
        SELECT payee_key, cycle, committee_id, field, value
        FROM no_page
        UNPIVOT (value FOR field IN (payee_name, payee_city, payee_state))
        GROUP BY payee_key, cycle, committee_id, field, value
        QUALIFY row_number() OVER (
            PARTITION BY payee_key, cycle, committee_id, field ORDER BY sum(amount) DESC, value
        ) = 1
    )
    GROUP BY payee_key, cycle, committee_id
)
SELECT
    grouped.payee_key,
    CAST(grouped.cycle AS INTEGER) AS cycle,
    grouped.committee_id,
    credited.candidate_id,
    display.name,
    display.city,
    display.state,
    CAST(grouped.amount AS DECIMAL(16, 2)) AS amount,
    CAST(grouped.payment_count AS INTEGER) AS payment_count
FROM grouped
JOIN display USING (payee_key, cycle, committee_id)
LEFT JOIN credited USING (payee_key, cycle, committee_id);
