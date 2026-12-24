-- check: federal
-- A `pas2` row's kind and side are the ones its transaction type gives (NEU-2057). A 24/48-hour
-- row (NEU-2165) has no transaction type: it is an independent expenditure, its side as filed or
-- none.
SELECT spending.source_record_id, spending.transaction_type, spending.kind, spending.support_oppose
FROM independent_expenditure AS spending
WHERE (spending.source_file = 'ie_24_48' AND (
        spending.kind <> 'ie'
        OR spending.transaction_type IS NOT NULL
        OR spending.support_oppose NOT IN ('S', 'O')
    ))
    OR (spending.source_file <> 'ie_24_48' AND NOT EXISTS (
        SELECT 1
        FROM (VALUES
            ('24E', 'ie', 'S'),
            ('24A', 'ie', 'O'),
            ('24C', 'coordinated', 'S'),
            ('24F', 'communication_cost', 'S'),
            ('24N', 'communication_cost', 'O')
        ) AS rule (transaction_type, kind, support_oppose)
        WHERE rule.transaction_type = spending.transaction_type
            AND rule.kind = spending.kind
            AND rule.support_oppose = spending.support_oppose
    ));
