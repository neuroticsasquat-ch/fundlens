-- A race's six outside-spending columns add up to its outside_spending_total, and so do a
-- committee's four totals to its own, a NULL kind as 0 (every-FEC-dollar spec §6.5). A total is NULL
-- only where every kind is: a state whose build holds no outside spending (state foundation spec
-- §3.4), never a federal row (gold_state_money_null.sql).
WITH spending AS (
    SELECT
        'race' AS "table",
        race_id AS id,
        outside_spending_total,
        [
            ie_support, ie_oppose, communication_cost_support, communication_cost_oppose,
            party_coordinated, electioneering
        ] AS kinds
    FROM race
    UNION ALL
    SELECT
        'committee_cycle',
        committee_id || '/' || cycle,
        outside_spending_total,
        [ie_total, communication_cost_total, party_coordinated_total, electioneering_total]
    FROM committee_cycle
)
SELECT "table", id, outside_spending_total, list_sum(kinds) AS kinds
FROM spending
WHERE outside_spending_total IS DISTINCT FROM list_sum(kinds);
