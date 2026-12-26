-- The receipts counted for the committees a bank reports on match the totals they report (state
-- foundation spec §5, §11): within 1% for at least 85% of those with a deposit report, and within
-- 1% over them all. Past either, a kind of receipt is lost or counted twice. One committee's
-- difference is most often in its own filing, so a few pass. One with no deposit report itemizes
-- nothing to compare, so is in the sums alone.
--
-- Counted is what `contribution`, `committee_transfer` and `organization_receipt` hold, the
-- unitemized money and the receipts that are no gift, less card fees. Gifts in kind (4xx) and what
-- a candidate paid out of pocket (332) never reach an account, so no total holds them. Nor does it
-- hold what an external activity report (13) lists until that is paid in, as another receipt.
--
-- A year not closed is compared through `settled`, three months before the newest bank report. A
-- bank reports a month within days of its end, and a committee can file a deposit months after it:
-- compared to the day, a sound build would fail. Until `settled` reaches the cycle's first month,
-- too few committees are left to judge. Until it reaches the end of the first year, a few large
-- deposits filed late are over 1% of the little money there is (up to 4.9%, replayed week by week
-- over the 2024 and 2026 cycles), so the overall limit is 10%.
WITH settled AS (
    SELECT last_day(max(period_end) - INTERVAL 3 MONTH) AS through
    FROM reported
    WHERE kind = 'bank'
),
counted_item AS (
    SELECT source_record_id, amount
    FROM contribution
    WHERE transaction_type NOT IN ('401', '332')
    UNION ALL
    SELECT source_record_id, amount FROM committee_transfer WHERE transaction_type <> '402'
    UNION ALL
    SELECT source_record_id, amount
    FROM organization_receipt
    WHERE transaction_type NOT IN ('402', '403', '405')
),
gift AS (
    SELECT item.Report_ID, sum(counted_item.amount) AS amount
    FROM ocpf_item AS item
    JOIN counted_item ON counted_item.source_record_id = CAST(item.Item_ID AS UBIGINT)
    GROUP BY item.Report_ID
),
compared AS (
    SELECT
        CPF_ID,
        greatest(
            max(period_end) FILTER (kind <> 'bank'),
            (SELECT through FROM settled)
        ) AS through
    FROM reported
    WHERE CPF_ID IN (SELECT CPF_ID FROM ocpf_report WHERE Report_Type_ID IN ('70', '71', '72'))
    GROUP BY CPF_ID
),
total AS (
    SELECT reported.CPF_ID, sum(reported.receipts) AS receipts
    FROM reported
    JOIN compared
        ON compared.CPF_ID = reported.CPF_ID AND reported.period_end <= compared.through
    GROUP BY reported.CPF_ID
),
counted AS (
    SELECT
        itemized.CPF_ID,
        sum(
            coalesce(gift.amount, 0) + itemized.unitemized + itemized.other - itemized.card_fees
        ) AS receipts,
        bool_or(itemized.Report_Type_ID = '60') AS has_deposit
    FROM itemized
    JOIN compared
        ON compared.CPF_ID = itemized.CPF_ID AND itemized.period_end <= compared.through
    LEFT JOIN gift ON gift.Report_ID = itemized.Report_ID
    WHERE itemized.Report_Type_ID <> '13'
    GROUP BY itemized.CPF_ID
),
difference AS (
    SELECT
        compared.CPF_ID,
        coalesce(counted.receipts, 0) AS counted,
        coalesce(total.receipts, 0) AS reported,
        coalesce(counted.has_deposit, false) AS has_deposit,
        abs(coalesce(counted.receipts, 0) - coalesce(total.receipts, 0))
            <= 0.01 * abs(coalesce(total.receipts, 0)) AS is_within
    FROM compared
    LEFT JOIN total ON total.CPF_ID = compared.CPF_ID
    LEFT JOIN counted ON counted.CPF_ID = compared.CPF_ID
)
SELECT
    count(*) FILTER (has_deposit) AS committees,
    count(*) FILTER (has_deposit AND is_within) AS within_1_percent,
    sum(counted) AS counted,
    sum(reported) AS reported
FROM difference
HAVING (SELECT through FROM settled) >= make_date({cycle} - 1, 1, 31)
    AND (
        count(*) FILTER (has_deposit AND is_within) < 0.85 * count(*) FILTER (has_deposit)
        OR abs(sum(counted) - sum(reported)) > abs(sum(reported)) * CASE
            WHEN (SELECT through FROM settled) >= make_date({cycle} - 1, 12, 31) THEN 0.01
            ELSE 0.10
        END
    );
