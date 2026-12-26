-- committee_transfer (state foundation spec §5): one row per receipt from another committee, as
-- its recipient reports it (`receipt`, 04_contribution.sql), so every side is 'receipt'.
--
-- The giver is the filer Related_CPF_ID names, which may be one with no report in the cycle. An
-- item without one, or with the recipient's own, is from the one committee of the cycle that has its name, compared as federal
-- names are: uppercase, letters and digits alone. Committee names repeat ("Sullivan Committee" is
-- 11 committees in the 2024 cycle), so a name several have, like a name none has or the
-- recipient's own, names no committee: the gift is an organization's (08_organization_receipt.sql).
CREATE TABLE committee_transfer AS
WITH gift_receipt AS (
    SELECT * REPLACE (nullif(Related_CPF_ID, CPF_ID) AS Related_CPF_ID)
    FROM receipt
    WHERE giver_kind = 'committee'
),
named AS (
    SELECT
        regexp_replace(upper(name), '[^A-Z0-9]', '', 'g') AS name_key,
        min(committee_id) AS committee_id
    FROM committee
    GROUP BY name_key
    HAVING count(*) = 1
),
given AS (
    SELECT
        gift_receipt.*,
        '{jurisdiction}-' || gift_receipt.CPF_ID AS recipient,
        coalesce('{jurisdiction}-' || gift_receipt.Related_CPF_ID, named.committee_id) AS giver
    FROM gift_receipt
    LEFT JOIN named
        ON gift_receipt.Related_CPF_ID IS NULL
        AND named.name_key = regexp_replace(upper(gift_receipt.full_name), '[^A-Z0-9]', '', 'g')
        AND named.committee_id <> '{jurisdiction}-' || gift_receipt.CPF_ID
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    CAST(given.Item_ID AS UBIGINT) AS source_record_id,
    '{jurisdiction}' AS jurisdiction,
    given.giver AS from_committee_id,
    given.recipient AS to_committee_id,
    raises_for.candidate_id,
    given.signed_amount AS amount,
    given.receipt_date AS date,
    given.Record_Type_ID AS transaction_type,
    'receipt' AS side
FROM given
LEFT JOIN raises_for ON raises_for.committee_id = given.recipient
WHERE given.giver IS NOT NULL;
