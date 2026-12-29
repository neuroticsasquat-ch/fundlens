-- donor_jurisdiction (state foundation spec §3.4): each donor's counted money and contributions in
-- each jurisdiction they gave in, over every cycle: donor_cycle's rows added up, so a donor known
-- only from JFC attributions there has a row of 0s. donor.total_all_cycles is their sum
-- (gold_donor_jurisdiction_total.sql).
CREATE TABLE donor_jurisdiction AS
SELECT
    donor_id,
    jurisdiction,
    CAST(sum(amount) AS DECIMAL(16, 2)) AS amount,
    CAST(sum(contribution_count) AS INTEGER) AS contribution_count
FROM donor_cycle
GROUP BY donor_id, jurisdiction;
