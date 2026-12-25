-- Every filer with a report in the cycle is a committee: money on a report whose filer is none
-- would be a receipt with no recipient.
SELECT DISTINCT CPF_ID, OCPF_Full_Name
FROM ocpf_report
WHERE '{jurisdiction}-' || CPF_ID NOT IN (SELECT committee_id FROM committee);
