-- organization_receipt (state foundation spec §5, ADR-0011): one row per receipt from an
-- organization (`receipt`, 04_contribution.sql): a union's, association's or corporation's, or one
-- filed as a committee's that names no committee (05_committee_transfer.sql). Most of those are
-- from unions and from PACs that file elsewhere, so they are kept, where a federal row typed PAC
-- that names no committee is dropped.
CREATE TABLE organization_receipt AS
WITH kept AS (
    SELECT *
    FROM receipt
    WHERE giver_kind = 'organization'
        OR (
            giver_kind = 'committee'
            AND CAST(Item_ID AS UBIGINT) NOT IN (SELECT source_record_id FROM committee_transfer)
        )
),
organization_name AS (
    SELECT raw, organization_key(raw) AS key
    FROM (SELECT DISTINCT full_name AS raw FROM kept)
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    CAST(kept.Item_ID AS UBIGINT) AS source_record_id,
    '{jurisdiction}' AS jurisdiction,
    kept.full_name AS organization_name,
    organization_name.key AS organization_key,
    kept.City AS city,
    kept.State AS state,
    kept.Zip AS zip,
    '{jurisdiction}-' || kept.CPF_ID AS recipient_committee_id,
    kept.signed_amount AS amount,
    kept.receipt_date AS date,
    kept.Record_Type_ID AS transaction_type,
    NULL::VARCHAR AS entity_type,
    kept.Report_Type_ID AS report_type,
    CASE WHEN kept.Is_Amendment = 'True' THEN 'A' ELSE 'N' END AS amendment_indicator,
    kept.Description AS memo_text,
    NULL::VARCHAR AS image_num,
    CAST(kept.Report_ID AS BIGINT) AS file_num,
    false AS from_raw_filing,
    -- The record type says it is an organization's, or a committee's that names none: no name
    -- was judged.
    false AS classified,
    false AS is_non_contribution_account,
    NULL::VARCHAR AS fec_line,
    false AS is_other_line,
    false AS is_returned_cost
FROM kept
LEFT JOIN organization_name ON organization_name.raw = kept.full_name;
