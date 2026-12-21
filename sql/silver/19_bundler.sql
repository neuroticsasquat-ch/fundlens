-- bundler (every-FEC-dollar spec §9, ADR-0018, NEU-3156): one row per bundler a committee's counted
-- Form 3L reports name, from the `SA3L` records of the raw filings (`electronic_target`, read by
-- `fec.raw_filings`). `bundling_report` (§7.5) holds only each report's two totals: no bulk file
-- names a lobbyist or registrant, no API endpoint lists them.
--
-- A Form 3L line is a Schedule A line, read with Schedule A's columns: 2024's counted filings hold
-- 502 of them, $53.2M, at 67 committees, each naming a lobbyist or registrant, with an employer
-- on 48% and no date at all (docs/spikes/raw-electronic-filings.md Q5g). Unlike a loan or a debt, a
-- report does not restate a bundler: each report lists what was bundled in its own period, so the
-- rows are not collapsed, and a bundler named on two reports has a row for each. A row is one
-- bundler on one report. Only a counted filing is read (`raw_filing.counted`, R1: the latest of its
-- amendment chain), so a bundler an amendment dropped from its report is no bundler of that report.
--
-- A bundled amount is already counted as the individuals' gifts in `contribution`, which no Form
-- 3L line reaches (`raw_receipt.sql` recovers itemized lines 11(a)(i) and 17(a) only). The table
-- is context, like `bundling_report`'s bundled total, and in no total: never an amount to add to
-- a receipt figure. It is not linked to `lobbyist_pac` or to a resolved donor.
--
-- The bundler is as filed: the organization's name, else 'LAST, FIRST', in capitals.
--
-- source_record_id is made from the line's filing, its transaction id and its place among the
-- lines of that filing with the same transaction id (a transaction id is meant to be unique on a
-- filing, but a repeat must not drop a line or give two rows one id; the place is given in the
-- order of the line's own fields, so a rebuild gives the same id to the same line): an MD5 of
-- them, so that it is the same on every build, where DuckDB's `hash` is not promised stable
-- across releases. The record is found by position, which every format whose records are read
-- (8.0 to 8.4: `FIRST_TARGET_FORMAT`) keeps for `SA`: 3 transaction id, 6 entity type, 7
-- organization name, 8 and 9 last and first name, 13 and 14 street, 15 city, 16 state, 17 zip, 21
-- bundled amount, 24 employer, 25 occupation. A test holds the positions to FEC's list.
CREATE TABLE bundler AS
WITH listed AS (
    SELECT
        f.committee_id,
        f.source_record_id AS filing,
        f.coverage_start,
        f.coverage_end,
        upper(trim(t.c3)) AS tran_id,
        upper(trim(t.c6)) AS entity_type,
        nullif(
            upper(
                trim(
                    coalesce(
                        nullif(trim(t.c7), ''),
                        concat_ws(', ', nullif(trim(t.c8), ''), nullif(trim(t.c9), ''))
                    )
                )
            ),
            ''
        ) AS bundler_name,
        nullif(
            upper(trim(concat_ws(' ', nullif(trim(t.c13), ''), nullif(trim(t.c14), '')))), ''
        ) AS street,
        nullif(upper(trim(t.c15)), '') AS city,
        nullif(upper(trim(t.c16)), '') AS state,
        nullif(trim(t.c17), '') AS zip,
        try_cast(nullif(trim(t.c21), '') AS DECIMAL(16, 2)) AS amount,
        nullif(upper(trim(t.c24)), '') AS employer,
        nullif(upper(trim(t.c25)), '') AS occupation
    FROM electronic_target AS t
    JOIN electronic_filing AS e ON e.filing = t.filing AND e.day = t.day
    JOIN raw_filing AS f ON f.source_record_id = t.filing
    WHERE f.counted AND f.committee_id IS NOT NULL AND upper(t.form_type) LIKE 'SA3L%'
),
placed AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY filing, tran_id
            ORDER BY
                bundler_name NULLS FIRST, amount NULLS FIRST, street NULLS FIRST, city NULLS FIRST,
                state NULLS FIRST, zip NULLS FIRST, employer NULLS FIRST, occupation NULLS FIRST,
                entity_type NULLS FIRST
        ) AS place
    FROM listed
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'fec' AS source,
    CAST(
        md5_number_lower(concat_ws('|', filing, coalesce(tran_id, ''), place)) % 9000000000000000000
        AS BIGINT
    ) AS source_record_id,
    'US' AS jurisdiction,
    committee_id,
    bundler_name,
    entity_type AS bundler_entity_type,
    street,
    city,
    state,
    zip,
    employer,
    occupation,
    amount,
    coverage_start,
    coverage_end,
    tran_id,
    filing AS file_num
FROM placed;
