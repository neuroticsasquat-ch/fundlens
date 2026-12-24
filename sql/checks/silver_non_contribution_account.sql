-- check: federal
-- A row is marked non-contribution-account money exactly when it is a type 10, 10J or 20Y to or
-- from a hybrid PAC (committee type V or W), or a 24I there whose memo begins
-- "* NON-CONTRIBUTION ACCOUNT", or a 10 or 10J at any committee whose memo begins, after any
-- punctuation, with the account's name in any filed spelling, in contribution and in
-- organization_receipt alike (NEU-2192, NEU-2203, NEU-2207, NEU-2400): an unmarked one would put
-- the account's money back in total_individual or total_from_organizations, a marked 22Y, or a 24I
-- without that memo, take contribution-account money out of it.
-- Except where the committee's raw filing files the row on another line (`placed_line`, NEU-2404):
-- a hybrid PAC's 10 filed on 11(a)(i) is that line's money, `fec_line` says so and it is not
-- marked (NEU-3267). A raw filing only moves a row off the account, never onto it, so a row the
-- rule above calls the account's is marked exactly when `fec_line` says it is, and a row it does
-- not call the account's is never marked.
WITH marking AS (
    SELECT 'contribution' AS in_table, source_record_id, transaction_type,
        recipient_committee_id, memo_text, is_non_contribution_account, fec_line
    FROM contribution
    UNION ALL
    SELECT 'organization_receipt', source_record_id, transaction_type, recipient_committee_id,
        memo_text, is_non_contribution_account, fec_line
    FROM organization_receipt
)
SELECT marking.in_table, marking.source_record_id, marking.transaction_type, committee.type,
    marking.is_non_contribution_account, marking.fec_line
FROM marking
LEFT JOIN committee ON committee.committee_id = marking.recipient_committee_id
CROSS JOIN LATERAL (
    SELECT coalesce(
        committee.type IN ('V', 'W') AND (
            marking.transaction_type IN ('10', '10J', '20Y')
            OR marking.transaction_type = '24I'
                AND starts_with(upper(marking.memo_text), '* NON-CONTRIBUTION ACCOUNT')
        )
        OR marking.transaction_type IN ('10', '10J')
            AND regexp_matches(upper(marking.memo_text), '^[^A-Z]*NON[- ]?CONTRIBUTION ACCOUNT'),
        false
    ) AS is_account
) AS rule
WHERE marking.is_non_contribution_account
        IS DISTINCT FROM coalesce(marking.fec_line = 'non-contribution account', false)
    OR marking.is_non_contribution_account AND NOT rule.is_account;
