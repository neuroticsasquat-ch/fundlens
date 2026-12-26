-- race (spec §7.1): every race of the seat calendar, its totals summed over race_candidate.
-- A race no one filed for (the fixture's 2024-H-MD-08) is a row with 0s. reported_cash_on_hand is
-- its candidates' reported_cash_on_hand_end added up, FEC's figures (every-FEC-dollar spec §4.4):
-- NULL when none has one, never 0, and in no other total. total_operating_expenditures is its
-- candidates' added up (every-FEC-dollar spec §5.5): spending, in no receipt total; NULL when none
-- of them has one, so a race before 2004 reads as not available, not as nothing spent. Its
-- outside spending by kind (every-FEC-dollar spec §6.5) is its candidates' added up, 0 where none
-- has a row, electioneering NULL where none has one (a race before 2010, or one whose live build
-- lacks the table). outside_spending_total is the six added up, a NULL electioneering as 0, never
-- NULL in a federal race: how much anyone but its candidates' committees spent on the race. Spending, in no receipt
-- total.
--
-- office, district and slug are the calendar's own, a state's included. In a state's race
-- (state foundation spec §3.4) a figure of a kind of money its build does not hold, or no state has,
-- is NULL and not 0 (00_committee_cycle.sql's money_held), whether or not it has a candidate, and
-- outside_spending_total is NULL where every kind is.
CREATE TABLE race AS
WITH candidates AS (
    SELECT
        race_id,
        count(*) AS candidate_count,
        sum(total_individual) AS total_individual,
        sum(total_committee) AS total_committee,
        sum(total_jfc_transfers) AS total_jfc_transfers,
        sum(ie_support) AS ie_support,
        sum(ie_oppose) AS ie_oppose,
        sum(communication_cost_support) AS communication_cost_support,
        sum(communication_cost_oppose) AS communication_cost_oppose,
        sum(party_coordinated) AS party_coordinated,
        sum(electioneering) AS electioneering,
        sum(total_operating_expenditures) AS total_operating_expenditures,
        sum(reported_cash_on_hand_end) AS reported_cash_on_hand
    FROM race_candidate
    GROUP BY race_id
)
SELECT
    race.race_id,
    race.jurisdiction,
    race.cycle,
    race.office,
    race.state,
    race.district,
    race.is_special,
    race.slug,
    CAST(coalesce(candidates.candidate_count, 0) AS INTEGER) AS candidate_count,
    CAST(coalesce(candidates.total_individual, 0) AS DECIMAL(16, 2)) AS total_individual,
    CASE
        WHEN money_held.has_transfers
            THEN CAST(coalesce(candidates.total_committee, 0) AS DECIMAL(16, 2))
    END AS total_committee,
    CASE
        WHEN money_held.is_federal
            THEN CAST(coalesce(candidates.total_jfc_transfers, 0) AS DECIMAL(16, 2))
    END AS total_jfc_transfers,
    CASE
        WHEN money_held.has_independent
            THEN CAST(coalesce(candidates.ie_support, 0) AS DECIMAL(16, 2))
    END AS ie_support,
    CASE
        WHEN money_held.has_independent
            THEN CAST(coalesce(candidates.ie_oppose, 0) AS DECIMAL(16, 2))
    END AS ie_oppose,
    CASE
        WHEN money_held.is_federal
            THEN CAST(coalesce(candidates.communication_cost_support, 0) AS DECIMAL(16, 2))
    END AS communication_cost_support,
    CASE
        WHEN money_held.is_federal
            THEN CAST(coalesce(candidates.communication_cost_oppose, 0) AS DECIMAL(16, 2))
    END AS communication_cost_oppose,
    CASE
        WHEN money_held.is_federal
            THEN CAST(coalesce(candidates.party_coordinated, 0) AS DECIMAL(16, 2))
    END AS party_coordinated,
    CAST(candidates.electioneering AS DECIMAL(16, 2)) AS electioneering,
    CASE
        WHEN money_held.has_independent OR candidates.electioneering IS NOT NULL
            THEN CAST(
                coalesce(candidates.ie_support, 0)
                    + coalesce(candidates.ie_oppose, 0)
                    + coalesce(candidates.communication_cost_support, 0)
                    + coalesce(candidates.communication_cost_oppose, 0)
                    + coalesce(candidates.party_coordinated, 0)
                    + coalesce(candidates.electioneering, 0)
                AS DECIMAL(16, 2)
            )
    END AS outside_spending_total,
    CAST(candidates.total_operating_expenditures AS DECIMAL(16, 2))
        AS total_operating_expenditures,
    CAST(candidates.reported_cash_on_hand AS DECIMAL(16, 2)) AS reported_cash_on_hand
FROM silver.race AS race
LEFT JOIN money_held USING (jurisdiction, cycle)
LEFT JOIN candidates USING (race_id);
