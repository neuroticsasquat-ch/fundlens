-- Every counted contribution went to a committee of its cycle (a silver check), so each cycle's
-- committees' receipts, own money included, add up to its cycle.total_amount; every organization
-- receipt did too, so their total_from_organizations add up to the cycle's silver organization
-- money, which is in no cycle figure (ADR-0011). A hybrid PAC's non-contribution account
-- (NEU-2192) is in total_non_contribution_account and in neither of the other two, and money on a
-- line no total_individual counts (NEU-2193, NEU-2205) is in total_other_lines alone, so the four
-- add up together: to cycle.total_amount and the organization money in the last two. Each
-- jurisdiction's committees add up to its own cycle row (state foundation spec §3.4), a figure of a
-- kind of money a state does not have, NULL there, as 0.
WITH committees AS (
    SELECT
        committee.jurisdiction,
        cycle,
        sum(
            total_individual
                + self_funding
                + coalesce(total_non_contribution_account, 0)
                + coalesce(total_other_lines, 0)
        ) AS total,
        sum(total_from_organizations) AS from_organizations
    FROM committee_cycle
    JOIN silver.committee AS committee USING (cycle, committee_id)
    GROUP BY committee.jurisdiction, cycle
),
organizations AS (
    SELECT
        jurisdiction,
        cycle,
        sum(amount) FILTER (WHERE is_non_contribution_account OR is_other_line) AS elsewhere,
        sum(amount) FILTER (WHERE NOT is_non_contribution_account AND NOT is_other_line)
            AS counted
    FROM silver.organization_receipt
    GROUP BY jurisdiction, cycle
)
SELECT
    cycle.jurisdiction,
    cycle.cycle,
    'total_individual + self_funding + total_non_contribution_account + total_other_lines'
        AS figure,
    coalesce(committees.total, 0) AS total,
    cycle.total_amount + coalesce(organizations.elsewhere, 0) AS expected
FROM cycle
LEFT JOIN committees USING (jurisdiction, cycle)
LEFT JOIN organizations USING (jurisdiction, cycle)
WHERE coalesce(committees.total, 0) <> cycle.total_amount + coalesce(organizations.elsewhere, 0)
UNION ALL
SELECT
    cycle.jurisdiction,
    cycle.cycle,
    'total_from_organizations',
    coalesce(committees.from_organizations, 0),
    coalesce(organizations.counted, 0)
FROM cycle
LEFT JOIN committees USING (jurisdiction, cycle)
LEFT JOIN organizations USING (jurisdiction, cycle)
WHERE coalesce(committees.from_organizations, 0) <> coalesce(organizations.counted, 0);
