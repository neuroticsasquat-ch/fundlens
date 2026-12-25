-- candidate (state foundation spec §3.2, §6): one row per candidate with a report in the cycle,
-- under the id their committee has.
--
-- The name, office and district are the latest report's, as the candidate stood in the cycle: the
-- filers file gives only the office sought today. The party is in that file alone, so is today's.
-- district is OCPF's code, on whichever map the candidate named it (an account opened for a seat
-- of the last map keeps its code). The name is written as the FEC writes one, a suffix after the
-- given name: `Hoey, Jr.` and `Robert` are `Hoey, Robert Jr.`.
--
-- OCPF gives no election year, incumbency or status here, and race_id waits for the races
-- (NEU-3126).
CREATE TABLE candidate AS
WITH filed AS (
    SELECT
        report.*,
        nullif(regexp_extract(OCPF_Candidate_Last_Name, '[, ]+((?:Jr|Sr)\.?|II|III|IV)$', 1, 'i'), '')
            AS suffix,
        regexp_replace(OCPF_Candidate_Last_Name, '[, ]+((?:Jr|Sr)\.?|II|III|IV)$', '', 'i')
            AS last_name
    FROM ocpf_latest_report AS report
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    '{jurisdiction}-' || filed.CPF_ID AS candidate_id,
    'ocpf' AS source,
    '{jurisdiction}' AS jurisdiction,
    concat_ws(', ', filed.last_name, nullif(concat_ws(' ', OCPF_Candidate_First_Name, suffix), ''))
        AS name,
    CASE WHEN filer."Party Affiliation" IS NOT NULL THEN coalesce(party.party, 'OTH') END AS party,
    NULL::SMALLINT AS election_year,
    office.office,
    '{jurisdiction}' AS state,
    CASE WHEN office.office IS NOT NULL THEN filed.OCPF_District_Code END AS district,
    NULL::VARCHAR AS incumbent_challenger_open,
    NULL::VARCHAR AS status,
    '{jurisdiction}-' || filed.CPF_ID AS principal_committee_id,
    NULL::VARCHAR AS race_id,
    NULL::VARCHAR AS alias_of
FROM filed
JOIN ocpf_filer AS filer ON filer."CPF ID" = filed.CPF_ID
JOIN account_type
    ON account_type.code = filer."Account Type Code" AND account_type.is_candidate = 'true'
LEFT JOIN office ON office.ocpf_office = filed.OCPF_Office
LEFT JOIN party ON party.label = filer."Party Affiliation";
