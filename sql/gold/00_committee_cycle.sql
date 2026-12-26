-- committee_cycle (spec §7.1, NEU-2039 §3): one row per committee of each cycle, every figure the
-- cycle's own, summed over that cycle's silver rows (NEU-2059).
--
-- total_individual and self_funding are the counted contributions it received, the candidate's own
-- money kept apart (a candidate committee's receipts would otherwise hide or include it).
-- total_from_committees is the receipt side of committee_transfer (what it recorded receiving);
-- total_to_candidates the disbursement side credited to a candidate (what it recorded giving; a 24K
-- whose recipient raises for no candidate of the cycle is to none, NEU-2075): one side each, never
-- both, so a gift on both sides is counted once in each figure, and a committee's top recipients
-- add up to its total_to_candidates. A giver->candidate pair whose 24Ks net negative for the cycle
-- is returned gifts, not gifts (NEU-2204): a void or refund is filed when it happens, and one of a
-- gift made last cycle has nothing here to net against. Such a pair is in
-- total_returned_by_candidates (a negative figure), not total_to_candidates, so neither goes below
-- 0 and the two add up to the giver's credited 24Ks; a pair netting 0 or more, a same-cycle void's,
-- nets inside total_to_candidates as before. total_from_organizations is the organization receipts
-- it recorded (ADR-0011), net of refunds, on the lines a total_individual counts: organization
-- money is the committee's only, in no candidate, race, cycle or donor figure.
-- total_non_contribution_account is a hybrid PAC's non-contribution account (NEU-2192),
-- individuals' and organizations' money alike: in neither
-- total_individual nor total_from_organizations, which hold its contribution account, the money
-- FEC's itemized figure (line 11(a)(i)) counts. 0 at every other committee. total_other_lines is
-- individuals' and organizations' money FEC files on a line no total_individual counts (silver's
-- is_other_line in contribution, NEU-2193, and in organization_receipt, NEU-2205): a national
-- party's convention, headquarters and recount accounts above all, a host committee's 18U gifts
-- from unregistered committees, transfers and loans. An organization's is in neither
-- total_from_organizations nor any other figure, so total_individual + total_from_organizations
-- compares with FEC's itemized figure like for like. The candidate's own money is self_funding
-- whatever its line (a loan's is line 13). total_refunds is the part of total_individual and
-- total_from_organizations FEC files on line 20 (NEU-2265): the counted refunds, by the same
-- filters, so 0 or less and never NULL. Both totals stay net of it (spec §7.1); FEC's gross basis
-- is total_individual + total_from_organizations - total_refunds. ie_total is the independent
-- expenditures it made, for and against candidates alike (silver's kind 'ie': 24E and 24A,
-- NEU-2057, and the 24/48-hour rows NEU-2165 adds, a row with no side too), net of corrections:
-- those naming no candidate of the cycle too, which are in no candidate's or race's figure. Its
-- coordinated expenditures and communication costs are not. Those are its other outside spending
-- (every-FEC-dollar spec §6.5, NEU-2168), counted the same way, both sides and every row:
-- communication_cost_total (kind 'communication_cost'), party_coordinated_total (kind
-- 'coordinated'), both 0 where it has no row; electioneering_total, its electioneering
-- communications' shares (silver electioneering_communication.amount), NULL, never 0, where it
-- has none, since a cycle before 2010 has no file and a build may lack the table (§2, older
-- builds). outside_spending_total is the four added up, a NULL electioneering_total as 0: never
-- NULL. Outside spending is in no receipt figure.
-- total_operating_expenditures is its counted operating expenditures (silver's `counted`,
-- every-FEC-dollar spec §5.2, §5.5), net as filed, in-kind outlays included: spending, in no
-- receipt figure. NULL, never 0, where it has no counted row: a cycle before 2004, or one whose
-- live build predates the table (§2, older builds), reads as not available, not as nothing spent;
-- counted rows netting to $0 are 0, and so are counted rows FEC filed with no amount (NEU-2569).
--
-- Who runs it and what lobbyists bundled to it, each the cycle's (every-FEC-dollar spec §7.7,
-- NEU-2176): is_leadership_pac where `cm` designates it D or the cycle's leadership file lists
-- it (silver leadership_pac, §7.2), so from `cm` alone before 2010; is_lobbyist_pac where silver
-- lobbyist_pac has its row (rule b, §7.2), never before 2010. sponsor_candidate_id and
-- sponsor_name are its leadership_pac row's, NULL without one: the id as silver gives it, an alias
-- too, which a candidate's leadership PACs are found through (v1 §7.1's redirect). A leadership
-- PAC's money stays its own, credited to no candidate, its sponsor included. bundled_total is
-- its silver bundling_report rows' amount (§7.6), 0 where it has none in a cycle whose build holds
-- the table (`silver_held`) from lobbyist_bundle's first cycle, 2010; NULL in any other cycle,
-- before 2010 or where the build predates the table (§2, older builds), so "not available" never
-- reads as "$0". Bundled gifts are already counted as individuals' contributions: bundled_total
-- is context, in no receipt figure and no total.
--
-- The reported_* fields are FEC's figures for the committee as filed, its silver reported_total row
-- (every-FEC-dollar spec §4.1, §4.4): NULL where it has no row or the cycle's file lacks the
-- measure, never 0, and never added to any figure above. itemized_total is fundlens's figure to
-- compare with reported_individual_itemized (FEC's line 11(a)(i), CONTEXT.md): total_individual +
-- total_from_organizations - total_refunds, gross of refunds as FEC's is, never NULL; a comparison
-- figure, in no race total or top list. coverage is itemized_total / reported_individual_itemized,
-- a ratio stored as computed, above 1 where fundlens counts more than FEC: NULL where the reported
-- figure is NULL or 0 (every cycle before 2008, a Form 4 or Form 5 filer), and at a conduit, whose
-- itemized figure includes the earmarks fundlens counts at their recipients (ADR-0004).
--
-- A state's committee (state foundation spec §3.4) differs in three ways. A figure of a kind of
-- money its build does not hold, or no state has, is NULL and not 0 (money_held, below); the
-- federal figures are never NULL but where said above. itemized_total takes a NULL
-- total_from_organizations as 0, so it is never NULL in a state either. Its gifts to candidates are
-- read from the candidates' side (gift_to_candidate, below). And its refunds are its counted rows
-- below 0, since it files on no FEC line.
-- 00_ so it runs first: candidate_cycle sums its credited committees' figures.

-- money_held: the kinds of money each jurisdiction's cycle has figures for. A federal cycle has
-- every one, a table its build predates included, which reads as 0 as it always has; a state's
-- only those whose silver table its build holds (`silver_held`). is_federal is also the test for
-- the kinds no state has: joint fundraising transfers, communication costs, party coordinated
-- expenditures, a hybrid PAC's non-contribution account and FEC's other lines. Read by
-- candidate_cycle, race and gold_state_money_null.sql too.
CREATE TEMP TABLE money_held AS
SELECT
    jurisdiction,
    cycle,
    jurisdiction = 'US' AS is_federal,
    is_federal OR bool_or(silver_table = 'committee_transfer') AS has_transfers,
    is_federal OR bool_or(silver_table = 'organization_receipt') AS has_organizations,
    is_federal OR bool_or(silver_table = 'independent_expenditure') AS has_independent
FROM silver_held
GROUP BY jurisdiction, cycle;

-- gift_to_candidate: each committee's gift credited to a candidate, once: the giver's own record of
-- it, the disbursement side, at the FEC, whose recipients' 18Ks are its twins; the recipient's
-- receipt in a state, whose givers' payments are spending and not in committee_transfer.
CREATE TEMP VIEW gift_to_candidate AS
SELECT jurisdiction, cycle, from_committee_id, candidate_id, amount
FROM silver.committee_transfer
WHERE candidate_id IS NOT NULL
    AND side = CASE WHEN jurisdiction = 'US' THEN 'disbursement' ELSE 'receipt' END;

CREATE TABLE committee_cycle AS
WITH received AS (
    SELECT
        cycle,
        recipient_committee_id AS committee_id,
        coalesce(
            sum(amount) FILTER (
                WHERE NOT is_self_funding
                    AND NOT is_non_contribution_account
                    AND NOT is_other_line
            ),
            0
        ) AS total_individual,
        coalesce(
            sum(amount) FILTER (
                WHERE NOT is_self_funding
                    AND NOT is_non_contribution_account
                    AND NOT is_other_line
                    AND CASE
                        WHEN jurisdiction = 'US' THEN fec_line = '20 refunds'
                        ELSE amount < 0
                    END
            ),
            0
        ) AS refunds,
        coalesce(sum(amount) FILTER (WHERE is_self_funding), 0) AS self_funding,
        coalesce(sum(amount) FILTER (WHERE is_non_contribution_account), 0)
            AS non_contribution_account,
        coalesce(sum(amount) FILTER (WHERE is_other_line AND NOT is_self_funding), 0)
            AS other_lines
    FROM silver.contribution
    GROUP BY cycle, recipient_committee_id
),
from_committees AS (
    SELECT cycle, to_committee_id AS committee_id, sum(amount) AS total_from_committees
    FROM silver.committee_transfer
    WHERE side = 'receipt'
    GROUP BY cycle, to_committee_id
),
from_organizations AS (
    SELECT
        cycle,
        recipient_committee_id AS committee_id,
        coalesce(
            sum(amount) FILTER (WHERE NOT is_non_contribution_account AND NOT is_other_line), 0
        ) AS total_from_organizations,
        coalesce(
            sum(amount) FILTER (
                WHERE NOT is_non_contribution_account
                    AND NOT is_other_line
                    AND CASE
                        WHEN jurisdiction = 'US' THEN fec_line = '20 refunds'
                        ELSE amount < 0
                    END
            ),
            0
        ) AS refunds,
        coalesce(sum(amount) FILTER (WHERE is_non_contribution_account), 0)
            AS non_contribution_account,
        coalesce(sum(amount) FILTER (WHERE is_other_line), 0) AS other_lines
    FROM silver.organization_receipt
    GROUP BY cycle, recipient_committee_id
),
given AS (
    SELECT cycle, from_committee_id AS committee_id, candidate_id, sum(amount) AS amount
    FROM gift_to_candidate
    GROUP BY cycle, from_committee_id, candidate_id
),
to_candidates AS (
    SELECT
        cycle,
        committee_id,
        coalesce(sum(amount) FILTER (WHERE amount >= 0), 0) AS total_to_candidates,
        coalesce(sum(amount) FILTER (WHERE amount < 0), 0) AS total_returned_by_candidates
    FROM given
    GROUP BY cycle, committee_id
),
independent AS (
    SELECT
        cycle,
        committee_id,
        sum(amount) FILTER (WHERE kind = 'ie') AS ie_total,
        sum(amount) FILTER (WHERE kind = 'communication_cost') AS communication_cost_total,
        sum(amount) FILTER (WHERE kind = 'coordinated') AS party_coordinated_total
    FROM silver.independent_expenditure
    GROUP BY cycle, committee_id
),
electioneering AS (
    SELECT cycle, committee_id, sum(amount) AS electioneering_total
    FROM silver.electioneering_communication
    GROUP BY cycle, committee_id
),
spent AS (
    SELECT cycle, committee_id, coalesce(sum(amount), 0) AS total_operating_expenditures
    FROM silver.operating_expenditure
    WHERE counted
    GROUP BY cycle, committee_id
),
leadership AS (
    SELECT cycle, committee_id, sponsor_candidate_id, sponsor_name, true AS is_listed
    FROM silver.leadership_pac
),
lobbyist AS (
    SELECT cycle, committee_id, true AS is_lobbyist_pac
    FROM silver.lobbyist_pac
),
bundled AS (
    SELECT cycle, committee_id, sum(amount) AS bundled_total
    FROM silver.bundling_report
    GROUP BY cycle, committee_id
),
bundling_cycle AS (
    SELECT DISTINCT jurisdiction, cycle, true AS has_bundling
    FROM silver_held
    WHERE silver_table = 'bundling_report' AND cycle >= 2010
),
totals AS (
    SELECT
        committee.committee_id,
        CAST(committee.cycle AS INTEGER) AS cycle,
        CAST(coalesce(received.total_individual, 0) AS DECIMAL(16, 2)) AS total_individual,
        CAST(coalesce(received.self_funding, 0) AS DECIMAL(16, 2)) AS self_funding,
        CASE
            WHEN money_held.has_transfers
                THEN CAST(coalesce(from_committees.total_from_committees, 0) AS DECIMAL(16, 2))
        END AS total_from_committees,
        CASE
            WHEN money_held.has_organizations
                THEN CAST(
                    coalesce(from_organizations.total_from_organizations, 0) AS DECIMAL(16, 2)
                )
        END AS total_from_organizations,
        CASE
            WHEN money_held.is_federal
                THEN CAST(
                    coalesce(received.non_contribution_account, 0)
                        + coalesce(from_organizations.non_contribution_account, 0)
                    AS DECIMAL(16, 2)
                )
        END AS total_non_contribution_account,
        CASE
            WHEN money_held.is_federal
                THEN CAST(
                    coalesce(received.other_lines, 0) + coalesce(from_organizations.other_lines, 0)
                    AS DECIMAL(16, 2)
                )
        END AS total_other_lines,
        CAST(
            coalesce(received.refunds, 0) + coalesce(from_organizations.refunds, 0) AS DECIMAL(16, 2)
        ) AS total_refunds,
        CASE
            WHEN money_held.has_transfers
                THEN CAST(coalesce(to_candidates.total_to_candidates, 0) AS DECIMAL(16, 2))
        END AS total_to_candidates,
        CASE
            WHEN money_held.has_transfers
                THEN CAST(coalesce(to_candidates.total_returned_by_candidates, 0) AS DECIMAL(16, 2))
        END AS total_returned_by_candidates,
        CASE
            WHEN money_held.has_independent
                THEN CAST(coalesce(independent.ie_total, 0) AS DECIMAL(16, 2))
        END AS ie_total,
        CASE
            WHEN money_held.is_federal
                THEN CAST(coalesce(independent.communication_cost_total, 0) AS DECIMAL(16, 2))
        END AS communication_cost_total,
        CASE
            WHEN money_held.is_federal
                THEN CAST(coalesce(independent.party_coordinated_total, 0) AS DECIMAL(16, 2))
        END AS party_coordinated_total,
        CAST(electioneering.electioneering_total AS DECIMAL(16, 2)) AS electioneering_total,
        CASE
            WHEN money_held.has_independent OR electioneering.electioneering_total IS NOT NULL
                THEN CAST(
                    coalesce(independent.ie_total, 0)
                        + coalesce(independent.communication_cost_total, 0)
                        + coalesce(independent.party_coordinated_total, 0)
                        + coalesce(electioneering.electioneering_total, 0)
                    AS DECIMAL(16, 2)
                )
        END AS outside_spending_total,
        CAST(spent.total_operating_expenditures AS DECIMAL(16, 2)) AS total_operating_expenditures,
        coalesce(committee.designation = 'D', false) OR coalesce(leadership.is_listed, false)
            AS is_leadership_pac,
        coalesce(lobbyist.is_lobbyist_pac, false) AS is_lobbyist_pac,
        leadership.sponsor_candidate_id,
        leadership.sponsor_name,
        CASE
            WHEN bundling_cycle.has_bundling
                THEN CAST(coalesce(bundled.bundled_total, 0) AS DECIMAL(16, 2))
        END AS bundled_total,
        committee.is_conduit
    FROM silver.committee AS committee
    LEFT JOIN received USING (cycle, committee_id)
    LEFT JOIN from_committees USING (cycle, committee_id)
    LEFT JOIN from_organizations USING (cycle, committee_id)
    LEFT JOIN to_candidates USING (cycle, committee_id)
    LEFT JOIN independent USING (cycle, committee_id)
    LEFT JOIN electioneering USING (cycle, committee_id)
    LEFT JOIN spent USING (cycle, committee_id)
    LEFT JOIN leadership USING (cycle, committee_id)
    LEFT JOIN lobbyist USING (cycle, committee_id)
    LEFT JOIN bundled USING (cycle, committee_id)
    LEFT JOIN bundling_cycle USING (jurisdiction, cycle)
    LEFT JOIN money_held USING (jurisdiction, cycle)
),
itemized AS (
    SELECT
        *,
        CAST(
            total_individual + coalesce(total_from_organizations, 0) - total_refunds
            AS DECIMAL(16, 2)
        ) AS itemized_total
    FROM totals
)
SELECT
    itemized.* EXCLUDE (is_conduit, itemized_total),
    reported.source_file AS reported_source_file,
    reported.period_start AS reported_period_start,
    reported.period_end AS reported_period_end,
    CAST(reported.receipts AS DECIMAL(16, 2)) AS reported_receipts,
    CAST(reported.disbursements AS DECIMAL(16, 2)) AS reported_disbursements,
    CAST(reported.cash_on_hand_start AS DECIMAL(16, 2)) AS reported_cash_on_hand_start,
    CAST(reported.cash_on_hand_end AS DECIMAL(16, 2)) AS reported_cash_on_hand_end,
    CAST(reported.debts_owed_by AS DECIMAL(16, 2)) AS reported_debts_owed_by,
    CAST(reported.debts_owed_to AS DECIMAL(16, 2)) AS reported_debts_owed_to,
    CAST(reported.individual_itemized AS DECIMAL(16, 2)) AS reported_individual_itemized,
    CAST(reported.individual_unitemized AS DECIMAL(16, 2)) AS reported_individual_unitemized,
    CAST(reported.individual_total AS DECIMAL(16, 2)) AS reported_individual_total,
    CAST(reported.individual_refunds AS DECIMAL(16, 2)) AS reported_individual_refunds,
    CAST(reported.party_contributions AS DECIMAL(16, 2)) AS reported_party_contributions,
    CAST(reported.other_committee_contributions AS DECIMAL(16, 2)) AS reported_other_committee_contributions,
    CAST(reported.candidate_contributions AS DECIMAL(16, 2)) AS reported_candidate_contributions,
    CAST(reported.candidate_loans AS DECIMAL(16, 2)) AS reported_candidate_loans,
    CAST(reported.other_loans AS DECIMAL(16, 2)) AS reported_other_loans,
    CAST(reported.candidate_loan_repayments AS DECIMAL(16, 2)) AS reported_candidate_loan_repayments,
    CAST(reported.other_loan_repayments AS DECIMAL(16, 2)) AS reported_other_loan_repayments,
    CAST(reported.transfers_in AS DECIMAL(16, 2)) AS reported_transfers_in,
    CAST(reported.transfers_out AS DECIMAL(16, 2)) AS reported_transfers_out,
    CAST(reported.independent_expenditures AS DECIMAL(16, 2)) AS reported_independent_expenditures,
    CAST(reported.party_coordinated AS DECIMAL(16, 2)) AS reported_party_coordinated,
    CAST(reported.operating_expenditures AS DECIMAL(16, 2)) AS reported_operating_expenditures,
    CAST(reported.federal_funds AS DECIMAL(16, 2)) AS reported_federal_funds,
    itemized.itemized_total,
    CASE
        WHEN NOT itemized.is_conduit AND reported.individual_itemized <> 0
            THEN CAST(itemized.itemized_total AS DOUBLE) / CAST(reported.individual_itemized AS DOUBLE)
    END AS coverage
FROM itemized
LEFT JOIN silver.reported_total AS reported USING (cycle, committee_id);
