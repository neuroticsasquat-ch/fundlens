-- ballot_measure_spending (state foundation spec §7): one row per payment for or against a
-- ballot measure by a spender that is not a ballot measure committee, from the reports OCPF types
-- BQS in `outside_spending`. Each report names one measure and one side.
--
-- `measure_report`, which silver_ballot_measure_spending_report.sql reads too, is the
-- reports on the cycle's measures. A report gives its measure's number and not its year. A measure
-- is on an even year's ballot and has no number before that year, so a report of the odd year after
-- is about the last election's. `Date` is the last day a report covers. OCPF files a regional
-- question's report as a state one with no number: like a local one's, it is left out.
--
-- Only an expenditure (301) is a payment. A report's liabilities (501) are money owed, in no
-- report's expenditure total, and are payments of a later report once paid. OCPF numbers each
-- record type's items apart, so an Item_ID identifies an item among the 301s alone.
CREATE TEMP TABLE measure_report AS
SELECT
    *,
    CAST(State_BQ_Number AS INTEGER) AS number,
    CASE "Position" WHEN 'Supported' THEN 'support' WHEN 'Opposed' THEN 'oppose' END AS side,
    -- Such spenders rarely have a filer number: one without is grouped by its organization key (§9)
    nullif(Filer_CPF_ID, '0') AS cpf_id
FROM ocpf_spending_report
WHERE Report_Type = 'BQS'
    AND BQ_Type = 'STATE'
    AND State_BQ_Number IS NOT NULL
    AND year(try_strptime("Date", '%m/%d/%Y')) BETWEEN {cycle} AND {cycle} + 1;

CREATE TABLE ballot_measure_spending AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    CAST(item.Item_ID AS UBIGINT) AS source_record_id,
    '{jurisdiction}' AS jurisdiction,
    '{jurisdiction}-{cycle}-question-' || report.number AS measure_id,
    report.side,
    '{jurisdiction}-' || coalesce(
        report.cpf_id, 'x' || left(sha256(organization_key(report.Filing_Entity)), 12)
    ) AS spender_id,
    report.Filing_Entity AS spender_name,
    concat_ws(' ', item.First_Name, item.Name) AS payee_name,
    CAST(item.Amount AS DECIMAL(14, 2)) AS amount,
    CAST(try_strptime(item."Date", '%m/%d/%Y') AS DATE) AS date,
    item.Description AS purpose,
    CAST(report.Misc_Report_ID AS BIGINT) AS file_num
FROM ocpf_spending_item AS item
JOIN measure_report AS report ON report.Misc_Report_ID = item.Report_ID
WHERE item.Record_Type_ID = '301';
