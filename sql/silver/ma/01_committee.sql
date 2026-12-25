-- committee (state foundation spec §3.2, §6): one row per filer with a report in the cycle, a
-- candidate with no committee included, since their money is filed under the same number.
--
-- The name is the one on the filer's latest report that gives one, as the year's files write it at
-- filing. A candidate who has no committee is `Candidate Only` or blank there, and takes their own
-- name. The treasurer, address and party are in the filers file alone, so are today's. Only a
-- candidate's or a party's committee has a party: the file calls some ballot measure committees and
-- PACs Democratic.
--
-- type is the FEC's code where the FEC has the kind, else fundlens's own (`states/ma/inputs.py`):
-- a House or Senate candidate's committee is H or S, and any other candidate's CAND.
-- designation is P for a candidate's own committee, which credits them its money. A segregated
-- fund (a recount, an inauguration, a legal defense) names its candidate and is not their
-- campaign's money, so has none; nor does any other committee. One that names no candidate of the
-- cycle has no candidate_id: some are a party committee's (2026: four of the Republican State
-- Committee's).
CREATE TABLE committee AS
WITH named AS (
    SELECT CPF_ID, OCPF_Comm_Name AS name
    FROM ocpf_report
    WHERE OCPF_Comm_Name <> 'Candidate Only'
    QUALIFY row_number() OVER (PARTITION BY CPF_ID ORDER BY recency) = 1
),
candidate_filer AS (
    SELECT report.CPF_ID
    FROM ocpf_latest_report AS report
    JOIN ocpf_filer AS filer ON filer."CPF ID" = report.CPF_ID
    JOIN account_type ON account_type.code = filer."Account Type Code"
    WHERE account_type.is_candidate = 'true'
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    '{jurisdiction}-' || report.CPF_ID AS committee_id,
    'ocpf' AS source,
    '{jurisdiction}' AS jurisdiction,
    coalesce(named.name, report.OCPF_Full_Name) AS name,
    nullif(concat_ws(', ', filer."Treasurer Last Name", filer."Treasurer First Name"), '')
        AS treasurer,
    filer."Comm Street Address" AS street,
    filer."Comm City" AS city,
    filer."Comm State" AS state,
    filer."Comm Zip Code" AS zip,
    CASE WHEN account_type.is_candidate = 'true' THEN 'P' END AS designation,
    CASE
        WHEN account_type.is_candidate = 'true' THEN office.committee_type
        ELSE account_type.committee_type
    END AS type,
    CASE
        WHEN filer."Party Affiliation" IS NOT NULL
            AND (account_type.is_candidate = 'true' OR account_type.committee_type = 'X')
            THEN coalesce(party.party, 'OTH')
    END AS party,
    NULL::VARCHAR AS filing_frequency,
    NULL::VARCHAR AS org_type,
    NULL::VARCHAR AS connected_org,
    '{jurisdiction}-' || candidate_filer.CPF_ID AS candidate_id,
    false AS is_conduit
FROM ocpf_latest_report AS report
LEFT JOIN named USING (CPF_ID)
LEFT JOIN ocpf_filer AS filer ON filer."CPF ID" = report.CPF_ID
LEFT JOIN account_type ON account_type.code = filer."Account Type Code"
LEFT JOIN office ON office.ocpf_office = report.OCPF_Office
LEFT JOIN party ON party.label = filer."Party Affiliation"
LEFT JOIN candidate_filer
    ON candidate_filer.CPF_ID = CASE
        WHEN account_type.is_candidate = 'true' THEN report.CPF_ID
        ELSE filer."Related Candidate CPF ID"
    END;
