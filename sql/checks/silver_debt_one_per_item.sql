-- check: federal
-- A debt is one row (every-FEC-dollar spec §9, NEU-3155): no committee has two rows with one
-- creditor and purpose, which is what a report restating the debt would give if its rows were
-- summed instead of the debt taken once at its latest balance. A debt with no purpose is a row
-- all the same, under its other fields.
SELECT committee_id, creditor_name, purpose, count(*) AS copies
FROM debt
GROUP BY committee_id, creditor_name, purpose
HAVING count(*) > 1;
