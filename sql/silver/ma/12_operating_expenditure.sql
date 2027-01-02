-- operating_expenditure (state foundation spec §5, §9; NEU-3143): one row per payment, counted or
-- not. The rules were measured on 2024 (docs/measurements/ma-spending-2024.md, NEU-3142), and the
-- `ma_` functions that hold them are states/ma/spending.py's.
--
-- `payment`, each payment once:
--
--   bank reports (70, 71, 72)           311, every debit of the account
--   periodic reports (10, 15, 36, 37,   301-304, 307, 308, 310, 314, 316, 317, 319, 320: those of
--   40-52), of everyone else            filers no bank reports for
--
-- Never read, since another item holds the money: sub-items (312, 318, 351, 354, 951, 952), and the
-- reports that hold only them (63, 65, 66, 80, 90), so no row here has a parent; what an account's
-- own reports (11, 12, 14) repeat of its bank's; a card fee (319) a deposit report (60) lists, which
-- never reached the account; late contribution (61) and external activity (13) reports. An
-- independent expenditure PAC's 315 is an independent_expenditure.
--
-- An initial report (10) covers days the filer's first bank report may also cover. An item the bank
-- lists too, the same amount within a week, is the bank's, so it is dropped.
CREATE TEMP TABLE payment AS
WITH listed AS (
    SELECT
        item.*,
        report.CPF_ID,
        report.Report_Type_ID,
        report.Is_Amendment,
        report.Report_Type_ID IN ('70', '71', '72') AS is_bank,
        concat_ws(' ', item.First_Name, coalesce(item.Clarified_Name, item.Name)) AS full_name,
        CAST(item.Amount AS DECIMAL(14, 2)) AS paid,
        -- A malformed date is null rather than a failed build.
        CAST(try_strptime(item.Date, '%m/%d/%Y') AS DATE) AS paid_on
    FROM ocpf_item AS item
    JOIN ocpf_report AS report ON report.Report_ID = item.Report_ID
    WHERE (report.Report_Type_ID IN ('70', '71', '72') AND item.Record_Type_ID = '311')
        OR (
            report.Report_Type_ID IN (
                '10', '15', '36', '37', '40', '41', '42', '43', '44', '45', '46', '47', '48', '49',
                '50', '51', '52'
            )
            AND item.Record_Type_ID IN (
                '301', '302', '303', '304', '307', '308', '310', '314', '316', '317', '319', '320'
            )
        )
)
SELECT * REPLACE (nullif(full_name, '') AS full_name)
FROM listed
WHERE Report_Type_ID <> '10'
    OR NOT EXISTS (
        SELECT 1
        FROM listed AS bank
        WHERE bank.is_bank
            AND bank.CPF_ID = listed.CPF_ID
            AND bank.paid = listed.paid
            AND bank.paid_on BETWEEN listed.paid_on - 7 AND listed.paid_on + 7
    );

-- The bank-reported committee behind each name on a report of `outside_spending`, which seldom
-- gives a filer number: one its name holds, else the one committee with that name, compared without
-- the words that vary. A name several share names none. NEU-3145's model of independent_expenditure
-- is to read it too, so its file must sort after this one.
CREATE TEMP TABLE spender_committee AS
WITH bank_filer AS (
    SELECT filer."CPF ID" AS CPF_ID, ma_spender_key(filer.Comm_Name) AS name_key
    FROM ocpf_filer AS filer
    WHERE filer."CPF ID" IN (
        SELECT CPF_ID FROM ocpf_report WHERE Report_Type_ID IN ('70', '71', '72')
    )
),
named AS (
    SELECT name_key, min(CPF_ID) AS CPF_ID
    FROM bank_filer
    WHERE name_key IS NOT NULL
    GROUP BY name_key
    HAVING count(*) = 1
),
spender AS (
    SELECT
        Filing_Entity,
        regexp_extract(Filing_Entity, '\b(\d{{5}})\b', 1) AS number,
        ma_spender_key(Filing_Entity) AS name_key
    FROM (SELECT DISTINCT Filing_Entity FROM ocpf_spending_report WHERE Filing_Entity IS NOT NULL)
)
SELECT spender.Filing_Entity, coalesce(numbered.CPF_ID, named.CPF_ID) AS CPF_ID
FROM spender
LEFT JOIN bank_filer AS numbered ON numbered.CPF_ID = spender.number
LEFT JOIN named ON named.name_key = spender.name_key
WHERE coalesce(numbered.CPF_ID, named.CPF_ID) IS NOT NULL;

-- What those committees reported as independent expenditures or electioneering communications: the
-- amount of each item and of each report's whole, with the day it was filed.
CREATE TEMP TABLE reported_independent AS
WITH item AS (
    SELECT
        spender_committee.CPF_ID,
        report.Misc_Report_ID,
        CAST(try_strptime(report.Filing_Date, '%m/%d/%Y') AS DATE) AS filed_on,
        CAST(item.Amount AS DECIMAL(14, 2)) AS amount
    FROM ocpf_spending_item AS item
    JOIN ocpf_spending_report AS report ON report.Misc_Report_ID = item.Report_ID
    JOIN spender_committee ON spender_committee.Filing_Entity = report.Filing_Entity
    -- A report's other items are what it received (200)
    WHERE report.Report_Type IN ('IE', 'EC') AND item.Record_Type_ID = '301'
)
SELECT CPF_ID, filed_on, amount FROM item
UNION
SELECT CPF_ID, filed_on, sum(amount) FROM item GROUP BY CPF_ID, Misc_Report_ID, filed_on;

-- OCPF's individual givers (201) of the cycle's two years, by the first word of their given names
-- and the last of their surnames: what tells a person's name from a firm's. A given name is one
-- borne with 20 surnames or more.
CREATE TEMP TABLE giver AS
SELECT DISTINCT
    regexp_extract(upper(First_Name), '^(\S+)', 1) AS given,
    regexp_extract(upper(Name), '(\S+)$', 1) AS surname
FROM ocpf_item
WHERE Record_Type_ID = '201' AND First_Name IS NOT NULL AND Name IS NOT NULL;

CREATE TEMP TABLE given_name AS
SELECT given
FROM giver
WHERE length(given) > 1
GROUP BY given
HAVING count(*) >= 20;

-- Each payee's name once: without the bank's wording, as its payee key, which a name of only the
-- bank's words has none of, and whether it is a person's.
CREATE TEMP TABLE payee AS
WITH stripped AS (
    SELECT raw, ma_strip_bank_wording(raw) AS name
    FROM (SELECT DISTINCT full_name AS raw FROM payment WHERE full_name IS NOT NULL)
),
keyed AS (
    SELECT raw, ma_payee_key(name) AS key, ma_person_name(name) AS person
    FROM stripped
)
SELECT
    raw,
    key,
    key IS NOT NULL
        AND person IS NOT NULL
        AND (
            (person.first, person.last) IN (SELECT (given, surname) FROM giver)
            OR (
                person.first IN (SELECT given FROM given_name)
                AND person.last IN (SELECT surname FROM giver)
            )
        ) AS is_person
FROM keyed;

-- Each payment's category. The purpose is the clarified one where the filer gave one.
CREATE TEMP TABLE placed_payment AS
WITH category AS (
    SELECT
        *,
        ma_spending_category(Record_Type_ID, Clarified_Purpose, Description, full_name) AS placed
    FROM (
        SELECT DISTINCT Record_Type_ID, Clarified_Purpose, Description, full_name
        FROM payment
    )
)
SELECT
    payment.*,
    category.placed.category AS spending_category,
    category.placed.source AS category_source
FROM payment
JOIN category
    ON category.Record_Type_ID = payment.Record_Type_ID
    AND category.Clarified_Purpose IS NOT DISTINCT FROM payment.Clarified_Purpose
    AND category.Description IS NOT DISTINCT FROM payment.Description
    AND category.full_name IS NOT DISTINCT FROM payment.full_name;

-- The bank payments that are not spending, or not this table's: the committee's own money moved
-- (CONTEXT.md), and an independent expenditure, which the committee also reports as one. They are
-- kept, since the bank's total holds them, and not counted.
CREATE TEMP TABLE uncounted_payment AS
WITH matched AS (
    SELECT
        Item_ID,
        Clarified_Purpose,
        Description,
        spending_category,
        -- By the amount, so only from $100: small ones repeat.
        paid >= 100 AND EXISTS (
            SELECT 1
            FROM reported_independent AS reported
            WHERE reported.CPF_ID = placed_payment.CPF_ID
                AND reported.amount = placed_payment.paid
                AND placed_payment.paid_on BETWEEN reported.filed_on - 30 AND reported.filed_on + 60
        ) AS is_reported
    FROM placed_payment
    WHERE is_bank
),
wording AS (
    SELECT
        *,
        ma_own_money(Clarified_Purpose, Description) AS is_own_money,
        ma_independent(Clarified_Purpose, Description, spending_category, is_reported)
            AS is_independent
    FROM (
        SELECT DISTINCT Clarified_Purpose, Description, spending_category, is_reported
        FROM matched
    )
)
SELECT matched.Item_ID
FROM matched
JOIN wording
    ON wording.Clarified_Purpose IS NOT DISTINCT FROM matched.Clarified_Purpose
    AND wording.Description IS NOT DISTINCT FROM matched.Description
    AND wording.spending_category = matched.spending_category
    AND wording.is_reported = matched.is_reported
WHERE wording.is_own_money OR wording.is_independent;

CREATE TABLE operating_expenditure AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    CAST(payment.Item_ID AS UBIGINT) AS source_record_id,
    '{jurisdiction}' AS jurisdiction,
    '{jurisdiction}-' || payment.CPF_ID AS committee_id,
    raises_for.candidate_id,
    payment.full_name AS payee_name,
    payee.key AS payee_key,
    payment.City AS payee_city,
    payment.State AS payee_state,
    payment.Zip AS payee_zip,
    payment.First_Name IS NOT NULL OR coalesce(payee.is_person, false) AS payee_is_person,
    payment.paid AS amount,
    payment.paid_on AS date,
    coalesce(payment.Clarified_Purpose, payment.Description) AS purpose,
    NULL::VARCHAR AS fec_category,
    payment.spending_category,
    payment.category_source,
    NULL::VARCHAR AS election_code,
    payment.Report_Type_ID AS report_type,
    CASE WHEN payment.Is_Amendment = 'True' THEN 'A' ELSE 'N' END AS amendment_indicator,
    NULL::VARCHAR AS memo_code,
    CASE WHEN payment.Clarified_Purpose IS NOT NULL THEN payment.Description END AS memo_text,
    NULL::VARCHAR AS entity_type,
    NULL::VARCHAR AS tran_id,
    NULL::VARCHAR AS back_ref_tran_id,
    NULL::UBIGINT AS parent_source_record_id,
    NULL::VARCHAR AS image_num,
    CAST(payment.Report_ID AS BIGINT) AS file_num,
    false AS is_in_kind,
    payment.Item_ID NOT IN (SELECT Item_ID FROM uncounted_payment) AS counted
FROM placed_payment AS payment
LEFT JOIN raises_for ON raises_for.committee_id = '{jurisdiction}-' || payment.CPF_ID
LEFT JOIN payee ON payee.raw = payment.full_name;
