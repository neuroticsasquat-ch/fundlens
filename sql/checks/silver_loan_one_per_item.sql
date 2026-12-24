-- check: federal
-- A loan is one row (every-FEC-dollar spec §9, NEU-3154): no committee has two rows with one lender,
-- date incurred and original amount, which is what a report restating the loan would give if its
-- rows were summed instead of the loan taken once at its latest balance. A loan with no
-- original amount or no date is a row all the same, under its other fields.
SELECT committee_id, lender_name, incurred_date, original_amount, count(*) AS copies
FROM loan
GROUP BY committee_id, lender_name, incurred_date, original_amount
HAVING count(*) > 1;
