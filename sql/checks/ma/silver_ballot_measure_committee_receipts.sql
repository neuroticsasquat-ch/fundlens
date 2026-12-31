-- The receipts counted for each ballot measure committee are, to the cent, what OCPF's API gives
-- as its receipts, year by year (state foundation spec §7, §11). Every committee of the 2024 and
-- 2026 cycles matched (2026-12-31), so a difference is a receipt lost or counted twice.
--
-- The API answers as of now, or as of its newest good copy, and the report files are built
-- nightly. So a committee's year is compared only where both stand at the same report: where the
-- API's cash on hand is the closing balance of the year's last report in the files.
WITH closing AS (
    SELECT CPF_ID, year(period_end) AS year, arg_max(end_balance, period_end) AS end_balance
    FROM reported
    WHERE end_balance IS NOT NULL
    GROUP BY ALL
),
counted AS (
    SELECT CPF_ID, year(period_end) AS year, sum(receipts) AS receipts
    FROM counted_report
    GROUP BY ALL
)
SELECT
    api.cpf_id,
    api.year,
    api.receipts AS reported,
    coalesce(counted.receipts, 0) AS counted
FROM ocpf_committee_year AS api
JOIN closing
    ON closing.CPF_ID = api.cpf_id
    AND closing.year = api.year
    AND closing.end_balance = api.cash_on_hand
LEFT JOIN counted ON counted.CPF_ID = api.cpf_id AND counted.year = api.year
WHERE api.receipts <> coalesce(counted.receipts, 0);
