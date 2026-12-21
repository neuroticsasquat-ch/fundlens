-- committee_loan (every-FEC-dollar spec §9, NEU-3154): each loan a committee's counted filings list
-- on Schedule C in a cycle (silver `loan`), at its balance on the last report of that cycle that
-- lists it, for the committee page and, through `candidate_id`, the candidate page. A loan the
-- committee owes nothing on is still listed: who lent the campaign its money is the question, not
-- only what is left of it. Ranked by the balance owed, then the amount lent, then the lender and
-- the date incurred; the whole list, with no cap: a committee's loans number a few, and the
-- balance owed is a total only over the whole.
--
-- A loan is never in any receipt total: its receipt is already in committee_cycle's figures
-- (silver `oth`'s 16C to 16R, and the reported totals), and a loan listed here adds to none of
-- them. Only committees committee_cycle holds are listed.
--
-- candidate_id is the candidate the committee is credited to in the cycle (`credited`, which
-- 01_candidate_cycle.sql builds: a principal or authorized committee, or the committee handed to a
-- second candidate whole), the id holding their money where it is an alias (candidate_redirect);
-- NULL for a committee credited to nobody, or to a candidate candidate_cycle holds no row of. is_candidate_loan is the filing's word that the money
-- is the candidate's own (silver `loan`).
CREATE TABLE committee_loan AS
WITH credit AS (
    SELECT
        credited.cycle,
        credited.committee_id,
        candidate_cycle.candidate_id
    FROM credited
    LEFT JOIN candidate_redirect AS redirect ON redirect.old_candidate_id = credited.candidate_id
    JOIN candidate_cycle
        ON candidate_cycle.cycle = credited.cycle
        AND candidate_cycle.candidate_id = coalesce(redirect.candidate_id, credited.candidate_id)
)
SELECT
    loan.committee_id,
    CAST(loan.cycle AS INTEGER) AS cycle,
    CAST(
        row_number() OVER (
            PARTITION BY loan.cycle, loan.committee_id
            ORDER BY
                loan.balance DESC NULLS LAST,
                loan.original_amount DESC NULLS LAST,
                loan.lender_name,
                loan.incurred_date,
                loan.source_record_id
        ) AS INTEGER
    ) AS rank,
    credit.candidate_id,
    loan.lender_name,
    loan.lender_entity_type,
    loan.lender_committee_id,
    loan.lender_candidate_id,
    coalesce(loan.is_candidate_loan, false) AS is_candidate_loan,
    CAST(loan.original_amount AS DECIMAL(16, 2)) AS original_amount,
    CAST(loan.balance AS DECIMAL(16, 2)) AS balance,
    loan.balance_as_of,
    loan.incurred_date,
    loan.due_date,
    loan.interest_rate,
    loan.is_secured,
    loan.collateral,
    loan.guarantors
FROM silver.loan AS loan
JOIN committee_cycle USING (cycle, committee_id)
LEFT JOIN credit USING (cycle, committee_id);
