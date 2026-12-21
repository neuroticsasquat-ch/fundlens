-- committee_debt (every-FEC-dollar spec §9, NEU-3155): each debt a committee's counted filings
-- list on Schedule D in a cycle (silver `debt`), at its balance on the last report of that cycle
-- that lists it, for the committee page. A debt the committee has paid off is still listed: who
-- the committee owed is the question, not only what is left. Ranked by the balance owed, then the
-- creditor and the purpose; the whole list, with no cap: the balance owed is a total only over the
-- whole.
--
-- A debt is shown as filed and is in no total fundlens computes: nothing here drops one, and none
-- is added to a figure of committee_cycle. Only committees committee_cycle holds are listed.
CREATE TABLE committee_debt AS
SELECT
    debt.committee_id,
    CAST(debt.cycle AS INTEGER) AS cycle,
    CAST(
        row_number() OVER (
            PARTITION BY debt.cycle, debt.committee_id
            ORDER BY
                debt.balance DESC NULLS LAST,
                debt.creditor_name,
                debt.purpose,
                debt.source_record_id
        ) AS INTEGER
    ) AS rank,
    debt.creditor_name,
    debt.creditor_entity_type,
    debt.purpose,
    CAST(debt.balance AS DECIMAL(16, 2)) AS balance,
    debt.balance_as_of
FROM silver.debt AS debt
JOIN committee_cycle USING (cycle, committee_id);
