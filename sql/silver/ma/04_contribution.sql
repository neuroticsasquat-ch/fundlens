-- contribution (state foundation spec §5): one row per itemized gift from a person, and per gift
-- or loan of a candidate's own to their campaign, marked is_self_funding.
--
-- `receipt`, which 05_committee_transfer.sql and 08_organization_receipt.sql read too, is every
-- item that is a receipt, counted once, with the kind of its giver:
--
--   individual    201, 401 in kind; 206, a candidate's loan; 332, what a candidate paid out of
--                 pocket as a gift
--   committee     202, 402 in kind, 209, a transfer between independent expenditure PACs
--   organization  203, a union's or association's, 403 in kind; 211, a corporation's, 405 in kind
--
-- A 305 is a deposit report's refund of a card gift: it subtracts, from the giver the refund
-- names. It gives no kind, so one with no first name is read as a 202 is. (A periodic report's
-- refund, 314, is spending, by spec §5.)
--
-- Never read, since another report or item holds the money: late contribution reports (61), the
-- reports that itemize others' items (63, 65, 66, 80, 90), and bank reports (70, 71, 72), whose few
-- items typed as gifts are payments the filer made, itemized by whom they paid. Every other record type is in no
-- gift: a lump of many givers' (210, 220, 420), which is unitemized; interest and other receipts
-- (204, 205, 207, 212); what a candidate paid out of pocket as a loan (331) and a loan forgiven
-- (404, 406); and a segregated fund's receipts (230), which are not a campaign's.
CREATE TEMP TABLE receipt AS
SELECT
    item.*,
    report.CPF_ID,
    report.Report_Type_ID,
    report.Is_Amendment,
    ocpf_name(report.OCPF_Candidate_Last_Name, report.OCPF_Candidate_First_Name) AS candidate_name,
    CASE
        WHEN item.Record_Type_ID IN ('201', '401', '206', '332') THEN 'individual'
        WHEN item.Record_Type_ID = '305' AND item.First_Name IS NOT NULL THEN 'individual'
        WHEN item.Record_Type_ID IN ('202', '402', '209', '305') THEN 'committee'
        ELSE 'organization'
    END AS giver_kind,
    -- An organization's or committee's name is now and then split over both columns.
    concat_ws(' ', item.Name, item.First_Name) AS full_name,
    -- Under the candidate's last name, suffix included, so a Jr's gift to a III is not the III's
    -- own, and their first given name: `Steven` gives to `Steven G.` as himself.
    coalesce(
        regexp_replace(upper(item.Name), '[^A-Z0-9]', '', 'g')
            = regexp_replace(upper(report.OCPF_Candidate_Last_Name), '[^A-Z0-9]', '', 'g')
        AND regexp_replace(split_part(upper(item.First_Name), ' ', 1), '[^A-Z0-9]', '', 'g')
            = regexp_replace(
                split_part(upper(report.OCPF_Candidate_First_Name), ' ', 1), '[^A-Z0-9]', '', 'g'
            ),
        false
    ) AS in_candidates_name,
    CASE
        WHEN item.Record_Type_ID = '305' THEN -abs(CAST(item.Amount AS DECIMAL(14, 2)))
        ELSE CAST(item.Amount AS DECIMAL(14, 2))
    END AS signed_amount,
    -- A malformed date is null rather than a failed build.
    CAST(try_strptime(item.Date, '%m/%d/%Y') AS DATE) AS receipt_date
FROM ocpf_item AS item
JOIN ocpf_report AS report ON report.Report_ID = item.Report_ID
WHERE report.Report_Type_ID NOT IN ('61', '63', '65', '66', '70', '71', '72', '80', '90')
    AND item.Record_Type_ID IN (
        '201', '401', '206', '332', '202', '402', '209', '203', '403', '211', '405', '305'
    );

-- Whom a receipt's recipient raises for: a candidate's own committee alone, never a segregated
-- fund. 05_committee_transfer.sql reads it too.
CREATE TEMP VIEW raises_for AS
SELECT committee_id, candidate_id
FROM committee
WHERE designation = 'P';

-- Each gift's giver as reported. A 332 names the shop the candidate paid, so its giver is the
-- candidate, and the shop goes in its memo.
CREATE TEMP TABLE gift AS
SELECT
    *,
    CASE
        WHEN Record_Type_ID = '332' THEN candidate_name
        ELSE ocpf_name(Name, First_Name)
    END AS contributor_name,
    CASE WHEN Record_Type_ID <> '332' THEN City END AS contributor_city,
    CASE WHEN Record_Type_ID <> '332' THEN State END AS contributor_state,
    CASE WHEN Record_Type_ID <> '332' THEN Zip END AS contributor_zip
FROM receipt
WHERE giver_kind = 'individual';

-- The contributor key's four parts, normalized as a federal gift's are (resolve.normalize), each
-- distinct value once. 07_contributor.sql reads them too.
CREATE TEMP TABLE contributor_name AS
SELECT raw, normalize_name(raw) AS name
FROM (SELECT DISTINCT contributor_name AS raw FROM gift WHERE contributor_name IS NOT NULL);

CREATE TEMP TABLE contributor_zip AS
SELECT raw, zip5(raw) AS zip5
FROM (SELECT DISTINCT contributor_zip AS raw FROM gift WHERE contributor_zip IS NOT NULL);

CREATE TEMP TABLE contributor_employer AS
SELECT raw, normalize_employer(raw) AS employer_norm
FROM (SELECT DISTINCT Employer AS raw FROM gift WHERE Employer IS NOT NULL);

CREATE TEMP TABLE contributor_occupation AS
SELECT raw, normalize_occupation(raw) AS occupation_norm
FROM (SELECT DISTINCT Occupation AS raw FROM gift WHERE Occupation IS NOT NULL);

CREATE TABLE contribution AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    CAST(gift.Item_ID AS UBIGINT) AS source_record_id,
    '{jurisdiction}' AS jurisdiction,
    gift.contributor_name,
    gift.contributor_city,
    gift.contributor_state,
    gift.contributor_zip,
    gift.Employer AS contributor_employer,
    gift.Occupation AS contributor_occupation,
    -- resolve.normalize.contributor_key, as sql/silver/04_contribution.sql spells it.
    concat_ws(
        '|',
        coalesce(cname.name.norm, ''),
        coalesce(czip.zip5, ''),
        coalesce(cemployer.employer_norm, ''),
        coalesce(coccupation.occupation_norm, '')
    ) AS contributor_key,
    NULL::BIGINT AS donor_id,
    '{jurisdiction}-' || gift.CPF_ID AS recipient_committee_id,
    raises_for.candidate_id,
    gift.signed_amount AS amount,
    gift.receipt_date AS date,
    gift.Record_Type_ID AS transaction_type,
    NULL::VARCHAR AS entity_type,
    gift.Report_Type_ID AS report_type,
    CASE WHEN gift.Is_Amendment = 'True' THEN 'A' ELSE 'N' END AS amendment_indicator,
    CASE
        WHEN gift.Record_Type_ID = '332' THEN concat_ws(': ', gift.Name, gift.Description)
        ELSE gift.Description
    END AS memo_text,
    NULL::VARCHAR AS conduit_committee_id,
    -- A candidate's loan or out-of-pocket gift, or any other gift in their own name.
    gift.Record_Type_ID IN ('206', '332') OR gift.in_candidates_name AS is_self_funding,
    false AS is_non_contribution_account,
    NULL::VARCHAR AS fec_line,
    false AS is_other_line,
    NULL::VARCHAR AS image_num,
    CAST(gift.Report_ID AS BIGINT) AS file_num,
    false AS from_raw_filing
FROM gift
LEFT JOIN raises_for ON raises_for.committee_id = '{jurisdiction}-' || gift.CPF_ID
LEFT JOIN contributor_name AS cname ON cname.raw = gift.contributor_name
LEFT JOIN contributor_zip AS czip ON czip.raw = gift.contributor_zip
LEFT JOIN contributor_employer AS cemployer ON cemployer.raw = gift.Employer
LEFT JOIN contributor_occupation AS coccupation ON coccupation.raw = gift.Occupation;
