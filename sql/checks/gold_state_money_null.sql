-- A figure is NULL exactly where its jurisdiction's cycle has no such money (state foundation spec
-- §3.4): a kind of money no state has, or one the state's build does not hold (money_held,
-- 00_committee_cycle.sql), and never on a federal row, whose table predating its build reads as 0.
-- So a page never shows "not loaded" as $0, nor $0 as "not loaded". race_candidate's figures are
-- candidate_cycle's.
WITH figure AS (
    SELECT
        committee.jurisdiction,
        committee_cycle.cycle,
        'committee_cycle' AS "table",
        committee_id AS id,
        unnest([
            struct_pack(name := 'total_from_committees', amount := total_from_committees, kind := 'transfers'),
            struct_pack(name := 'total_to_candidates', amount := total_to_candidates, kind := 'transfers'),
            struct_pack(name := 'total_returned_by_candidates', amount := total_returned_by_candidates, kind := 'transfers'),
            struct_pack(name := 'total_from_organizations', amount := total_from_organizations, kind := 'organizations'),
            struct_pack(name := 'ie_total', amount := ie_total, kind := 'independent'),
            struct_pack(name := 'total_non_contribution_account', amount := total_non_contribution_account, kind := 'federal'),
            struct_pack(name := 'total_other_lines', amount := total_other_lines, kind := 'federal'),
            struct_pack(name := 'communication_cost_total', amount := communication_cost_total, kind := 'federal'),
            struct_pack(name := 'party_coordinated_total', amount := party_coordinated_total, kind := 'federal')
        ]) AS figure
    FROM committee_cycle
    JOIN silver.committee AS committee USING (cycle, committee_id)
    UNION ALL
    SELECT
        jurisdiction,
        cycle,
        "table",
        id,
        unnest([
            struct_pack(name := 'total_committee', amount := total_committee, kind := 'transfers'),
            struct_pack(name := 'ie_support', amount := ie_support, kind := 'independent'),
            struct_pack(name := 'ie_oppose', amount := ie_oppose, kind := 'independent'),
            struct_pack(name := 'total_jfc_transfers', amount := total_jfc_transfers, kind := 'federal'),
            struct_pack(name := 'communication_cost_support', amount := communication_cost_support, kind := 'federal'),
            struct_pack(name := 'communication_cost_oppose', amount := communication_cost_oppose, kind := 'federal'),
            struct_pack(name := 'party_coordinated', amount := party_coordinated, kind := 'federal')
        ])
    FROM (
        SELECT
            candidate.jurisdiction,
            candidate_cycle.*,
            'candidate_cycle' AS "table",
            candidate_id AS id
        FROM candidate_cycle
        JOIN silver.candidate AS candidate USING (cycle, candidate_id)
        UNION ALL BY NAME
        SELECT race.*, 'race' AS "table", race_id AS id
        FROM race
    )
)
SELECT "table", id, cycle, figure.name, figure.amount
FROM figure
LEFT JOIN money_held USING (jurisdiction, cycle)
WHERE (figure.amount IS NOT NULL) IS DISTINCT FROM CASE figure.kind
    WHEN 'transfers' THEN money_held.has_transfers
    WHEN 'organizations' THEN money_held.has_organizations
    WHEN 'independent' THEN money_held.has_independent
    ELSE money_held.is_federal
END;
