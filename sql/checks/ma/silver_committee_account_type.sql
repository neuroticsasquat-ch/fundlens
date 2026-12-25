-- Every filer with a report in the cycle has an account type `states/ma/account_types.csv` maps:
-- one it lacks, or a filer the filers file lacks, would be a committee of no known kind.
SELECT report.CPF_ID, report.OCPF_Full_Name, filer."Account Type Code" AS account_type
FROM ocpf_latest_report AS report
LEFT JOIN ocpf_filer AS filer ON filer."CPF ID" = report.CPF_ID
WHERE filer."Account Type Code" IS NULL
    OR filer."Account Type Code" NOT IN (SELECT code FROM account_type);
