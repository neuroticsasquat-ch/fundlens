-- A loan listed under a candidate is listed under one of the cycle's candidates (every-FEC-dollar
-- spec §9, NEU-3154): the candidate page it is shown on exists, and is not an alias's, which holds
-- no money and redirects.
SELECT committee_loan.cycle, committee_loan.committee_id, committee_loan.rank, committee_loan.candidate_id
FROM committee_loan
WHERE committee_loan.candidate_id IS NOT NULL
    AND (
        NOT EXISTS (
            SELECT 1
            FROM candidate_cycle
            WHERE candidate_cycle.cycle = committee_loan.cycle
                AND candidate_cycle.candidate_id = committee_loan.candidate_id
        )
        OR EXISTS (
            SELECT 1
            FROM candidate_redirect
            WHERE candidate_redirect.old_candidate_id = committee_loan.candidate_id
        )
    );
