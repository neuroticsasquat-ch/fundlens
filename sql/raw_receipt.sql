-- What the raw filings give the bulk files' itemized receipts (every-FEC-dollar spec §9, ADR-0018,
-- NEU-2206). Run once per cycle, after silver `raw_filing` (00_raw_filing.sql) and before any model
-- reads `indiv` or `oth`: it leaves them as views that say what the committees filed.
--
-- The bulk files carry less than was filed: some Schedule A rows are missing, some whole reports
-- are, and every amount is written in whole dollars (docs/spikes/raw-electronic-filings.md Q4, Q7;
-- docs/measurements/summary-files-2024.md Q9). A raw Schedule A row and a bulk row are the same
-- transaction when they share (FILE_NUM, TRAN_ID) in capitals: unique among a filing's raw rows
-- (Q4a), and shared by the rows FEC's own files repeat, which `register_bulk` has already read
-- once. The capitals are NEU-3265's: FEC's bulk files write every TRAN_ID in capitals, the raw
-- filing keeps what the filer's software wrote (`SA11Ai-CN20331` of Trail Blazer, `11ai-000650225`
-- of NGP VAN's), so matched as written no row of such a filing matched and the recovery added
-- every row beside its bulk row, 213,496 rows ($21.8M) of 2024's, at 199 committees. A key is
-- folded with `upper()`, the one change between the two forms found in the nine filings of the
-- largest such committees checked (no space, no prefix, no other filing number). The cost: two raw
-- rows of one filing whose keys differ only in case are one transaction here, and the first, by
-- line, is kept; none was found in those nine filings' 48,000 rows. Rows of
-- a conduit's filings (`conduit`, ActBlue and WinRed) are left alone: FEC's bulk files hold the
-- conduit's side of each earmark in other rows, and 166M of the conduits' raw rows are lines the
-- recipients itemize (Q7a, "conduits apart").
--
-- Only a counted filing is read (`raw_filing.counted`, R1: the latest of its amendment chain).
--
-- 1. Cents. Where a raw row has a bulk match, the filed amount replaces the bulk one when the two
--    differ by under a dollar (the bulk files round), or when the row is on an itemized line,
--    where a filer's amount is the amount (a DCCC $50,000 receipt written -$50,000 in `indiv`,
--    Q9k). A match on any other line keeps the bulk sign: 415,742 rows of 2024's matches have the
--    opposite one (Q4e), and the bulk files file some receipts' offsets and refunds the other way
--    round on purpose. The match is the first, by SUB_ID, of the bulk rows sharing the key.
--    A bulk row whose TRAN_ID is a filed row's followed by S000, S001 and so on is a piece FEC
--    split that row into (NEU-3158): it takes the row's line and keeps its own amount, and the
--    row counts as one the bulk files hold.
-- 2. Missing rows and whole missing reports. A raw row of an itemized line (11(a)(i), written
--    SA11AI or SA11A1 by Form 3 and 3X, and 17(a), SA17A, by Form 3P), not a memo line, from an
--    individual or an organization, that no bulk row has, becomes a bulk-shaped `indiv` row of
--    type 15, the receipt FEC's own files type it, so that every rule that reads `indiv` keeps or
--    drops it as it does a bulk row. Its SUB_ID is made, from its filing and TRAN_ID, in a range
--    above FEC's (9e18 and up; 2026's are about 4.3e18) and the same on every build: an MD5 of
--    the two, where DuckDB's `hash` is not promised stable across releases. A row on a line
--    FEC's itemized figure leaves out (11(c), 17, a memo line) is not recovered: those the bulk
--    files hold or the figure does not count (Q7 reads the same three lines).
--    A counted filing that the bulk files hold no row of, whose chain has an earlier filing that
--    they do, is not recovered: FEC kept that earlier version's rows for the report, and adding
--    the amendment's would count it twice. `raw_receipt_skipped` lists those filings.
--    Nor is a row the bulk files hold under a file number the raw filings do not (NEU-3158,
--    `raw_elsewhere` below).
--    Nor is a lump-sum line (NEU-3313): some filers put one itemized line on Schedule A for all
--    their small gifts, named "Donors, Unitemized" or "Unitemized total" (Obama for America,
--    $245.8M in 2008 and $233.6M in 2012). That is individuals' unitemized money, whatever entity
--    type the filer gave the line, which FEC reports as its own figure and its bulk files do
--    not itemize. It is known by its name alone: unitemized or non-itemized, with the spellings
--    filers use, or lump sum. A lump-sum row the bulk files hold is left as they have it, and
--    FEC counts it.
--
-- 3. The filed line (NEU-2404). Every bulk row with a raw match carries the code of the line its raw row is
--    on (`SA11AI`, `SA17`) as `filed_code`, NULL where it has none: `fec.lines.placed_line` puts
--    the row on that line in silver `contribution` and `organization_receipt`, where `fec_line`
--    alone could only infer it from the row's type, memo and TRAN_ID. A row this model adds is on
--    an itemized line by construction and carries its own.
--
-- `filed_code` and `from_raw_filing` are the last columns of `indiv` and of `oth` (NULL and false
-- on a row of `oth` no raw row matches), so the models that read `SELECT *` of both stay
-- aligned and the silver tables can mark a row.
--
-- 4. The memo parent (NEU-2275). A memo line's raw row names its parent by `BACK_REF_TRAN_ID`, which
--    the bulk files drop. `raw_memo_parent` has one row for each such line of a counted filing
--    whose parent is on the same filing's Schedule A, and says whether the line is a gift of its
--    own: only when the parent is no memo line and no row of `indiv` or `oth`, neither one the
--    bulk files hold nor one this model adds (2., NEU-3285). The orphaned
--    attribution rule (04_contribution.sql, NEU-2198) drops the lines it says are not, and keeps
--    its own verdict on every line with no row here (no `BACK_REF_TRAN_ID`, a parent on no
--    Schedule A of the filing, a filing that is not read).
--
-- Nothing here changes a row's TRANSACTION_TP.
CREATE TEMP TABLE raw_schedule_a AS
SELECT
    s.filing,
    f.committee_id,
    upper(s.tran_id) AS tran_id,
    s.line,
    s.amount,
    CAST(try_strptime(s.date, '%Y%m%d') AS DATE) AS date,
    upper(nullif(trim(s.back_ref), '')) AS back_ref,
    upper(coalesce(s.memo_code, '')) = 'X' AS is_memo,
    -- A lump-sum line, by its name (2. above, NEU-3313).
    regexp_matches(
        coalesce(s.name, ''),
        'UN[- ]?I+T[EI]M[IU]Z|NON[- ]?ITEMIZ|(^|[^A-Z])LUMP[ ,-]*SUMS?([^A-Z]|$)',
        'i'
    ) AS is_lump
FROM electronic_schedule_a AS s
JOIN electronic_filing AS e ON e.filing = s.filing AND e.day = s.day
JOIN raw_filing AS f ON f.source_record_id = s.filing
WHERE f.counted
    AND f.committee_id NOT IN (SELECT committee_id FROM conduit)
    AND nullif(trim(s.tran_id), '') IS NOT NULL
    AND s.amount IS NOT NULL;

-- Each bulk row with a raw match: indiv's and oth's rows, the first of each key by SUB_ID. A key is
-- in capitals on both sides (NEU-3265).
--
-- FEC's bulk files split some filed rows into pieces, each the row's TRAN_ID followed by S000,
-- S001 and so on: a joint gift between its two givers, and a $10,000,000 one into two $5,000,000
-- rows (NEU-3158). A piece matches the filed row too (`exact` false), so the row is not added
-- beside its pieces. A bulk row that a filed row has under its own TRAN_ID is that row, and no
-- piece of another.
CREATE TEMP VIEW raw_bulk AS
SELECT
    *,
    unnest(
        CASE
            WHEN regexp_matches(TRAN_ID, '.S[0-9][0-9][0-9]$') THEN [TRAN_ID, left(TRAN_ID, -4)]
            ELSE [TRAN_ID]
        END
    ) AS match_key
FROM (
    SELECT
        'indiv' AS source, SUB_ID, FILE_NUM, CMTE_ID, upper(TRAN_ID) AS TRAN_ID,
        TRANSACTION_AMT, TRANSACTION_DT
    FROM indiv
    UNION ALL
    SELECT
        'oth', SUB_ID, FILE_NUM, CMTE_ID, upper(TRAN_ID), TRANSACTION_AMT, TRANSACTION_DT
    FROM oth
);

CREATE TEMP TABLE raw_match AS
SELECT
    bulk.source,
    bulk.SUB_ID,
    bulk.FILE_NUM AS filing,
    bulk.TRAN_ID AS tran_id,
    raw_schedule_a.tran_id AS filed_tran_id,
    raw_schedule_a.tran_id = bulk.TRAN_ID AS exact,
    bulk.TRANSACTION_AMT AS bulk_amount,
    raw_schedule_a.amount AS filed_amount,
    raw_schedule_a.line
FROM raw_bulk AS bulk
JOIN raw_schedule_a
    ON raw_schedule_a.filing = bulk.FILE_NUM AND raw_schedule_a.tran_id = bulk.match_key
WHERE bulk.FILE_NUM IN (SELECT filing FROM raw_schedule_a)
QUALIFY row_number() OVER (
    PARTITION BY bulk.FILE_NUM, bulk.TRAN_ID ORDER BY exact DESC, bulk.SUB_ID, bulk.source
) = 1;

-- The raw rows the bulk files hold under a file number the raw filings do not. FEC's daily archive
-- lacks some amendments (Sierra Club's 842062), so the filing they replaced still counts here while
-- the bulk files hold the amendment's rows (NEU-3158, $38.7M of 2008 doubled). Row by row, not
-- filing by filing: before 2015 FEC's individuals file holds only gifts of $200 or more, so the
-- amendment's smaller ones are in no bulk row. The committee, TRAN_ID and date are the same, and
-- the amount within a dollar (the bulk files round), or no larger for a piece of a split row.
CREATE TEMP TABLE raw_elsewhere AS
SELECT DISTINCT raw_schedule_a.filing, raw_schedule_a.tran_id
FROM raw_bulk AS bulk
JOIN raw_schedule_a
    ON raw_schedule_a.committee_id = bulk.CMTE_ID
    AND raw_schedule_a.tran_id = bulk.match_key
    AND raw_schedule_a.date = CAST(try_strptime(bulk.TRANSACTION_DT, '%m%d%Y') AS DATE)
WHERE bulk.FILE_NUM NOT IN (SELECT filing FROM electronic_filing)
    AND CASE
        WHEN bulk.match_key = bulk.TRAN_ID
            THEN abs(bulk.TRANSACTION_AMT - raw_schedule_a.amount) < 1
        ELSE abs(bulk.TRANSACTION_AMT) <= abs(raw_schedule_a.amount) + 1
    END;

DROP VIEW raw_bulk;

-- The line each matched bulk row was filed on (NEU-2404).
CREATE TEMP TABLE raw_filed_code AS
SELECT source, SUB_ID, line AS filed_code FROM raw_match;

CREATE TEMP TABLE raw_correction AS
SELECT source, SUB_ID, CAST(filed_amount AS DECIMAL(14, 2)) AS filed_amount
FROM raw_match
WHERE exact
    AND filed_amount <> bulk_amount
    AND (
        abs(filed_amount - bulk_amount) < 1
        OR line IN ('SA11AI', 'SA11A1', 'SA17A')
    );

-- The filings the bulk files hold a row of at all.
CREATE TEMP TABLE raw_bulk_filing AS
SELECT FILE_NUM AS filing FROM indiv WHERE FILE_NUM IS NOT NULL GROUP BY FILE_NUM
UNION
SELECT FILE_NUM FROM oth WHERE FILE_NUM IS NOT NULL GROUP BY FILE_NUM;

-- The keys the bulk files hold, of the filings a memo line of the raw filings sits on.
CREATE TEMP TABLE raw_memo_filing AS
SELECT DISTINCT filing FROM raw_schedule_a WHERE is_memo AND back_ref IS NOT NULL;

CREATE TEMP TABLE raw_bulk_key AS
SELECT FILE_NUM, upper(TRAN_ID) AS TRAN_ID FROM indiv
WHERE FILE_NUM IN (SELECT filing FROM raw_memo_filing)
UNION
SELECT FILE_NUM, upper(TRAN_ID) FROM oth WHERE FILE_NUM IN (SELECT filing FROM raw_memo_filing)
UNION
-- A row FEC split is held too, under the TRAN_ID it was filed with, and so is one held under
-- another file number.
SELECT filing, filed_tran_id FROM raw_match WHERE NOT exact
UNION
SELECT filing, tran_id FROM raw_elsewhere;

DROP TABLE raw_memo_filing;

CREATE TEMP TABLE raw_receipt_skipped AS
SELECT DISTINCT later.source_record_id AS filing
FROM raw_filing AS later
JOIN raw_filing AS earlier
    ON earlier.committee_id = later.committee_id
    AND earlier.chain_root_file_num = later.chain_root_file_num
    AND earlier.source_record_id < later.source_record_id
WHERE later.counted
    AND later.source_record_id NOT IN (SELECT filing FROM raw_bulk_filing)
    AND earlier.source_record_id IN (SELECT filing FROM raw_bulk_filing);

CREATE TEMP TABLE raw_missing AS
SELECT raw_schedule_a.filing, raw_schedule_a.tran_id
FROM raw_schedule_a
WHERE raw_schedule_a.line IN ('SA11AI', 'SA11A1', 'SA17A')
    AND NOT raw_schedule_a.is_memo
    AND NOT raw_schedule_a.is_lump
    AND raw_schedule_a.filing NOT IN (SELECT filing FROM raw_receipt_skipped)
    AND NOT EXISTS (
        SELECT 1
        FROM raw_match
        WHERE raw_match.filing = raw_schedule_a.filing
            AND raw_match.filed_tran_id = raw_schedule_a.tran_id
    )
    AND NOT EXISTS (
        SELECT 1
        FROM raw_elsewhere
        WHERE raw_elsewhere.filing = raw_schedule_a.filing
            AND raw_elsewhere.tran_id = raw_schedule_a.tran_id
    );

DROP TABLE raw_match;
DROP TABLE raw_elsewhere;

-- One `indiv` row for each, in the catalogue's columns, its TRAN_ID in capitals like a bulk row's
-- (NEU-3265). A row whose filing carries a key twice has its first (Q4a says none does): a made
-- SUB_ID must be unique.
CREATE TEMP TABLE raw_recovered AS
SELECT
    f.committee_id AS CMTE_ID,
    CASE WHEN right(upper(f.form), 1) IN ('N', 'A', 'T') THEN right(upper(f.form), 1) ELSE 'N' END
        AS AMNDT_IND,
    f.report_code AS RPT_TP,
    CAST(NULL AS VARCHAR) AS TRANSACTION_PGI,
    CAST(NULL AS VARCHAR) AS IMAGE_NUM,
    '15' AS TRANSACTION_TP,
    s.entity AS ENTITY_TP,
    s.name AS NAME,
    s.city AS CITY,
    s.state AS STATE,
    s.zip AS ZIP_CODE,
    s.employer AS EMPLOYER,
    s.occupation AS OCCUPATION,
    strftime(try_strptime(s.date, '%Y%m%d'), '%m%d%Y') AS TRANSACTION_DT,
    CAST(s.amount AS DECIMAL(14, 2)) AS TRANSACTION_AMT,
    nullif(trim(s.donor_committee_id), '') AS OTHER_ID,
    upper(s.tran_id) AS TRAN_ID,
    s.filing AS FILE_NUM,
    CAST(NULL AS VARCHAR) AS MEMO_CD,
    nullif(trim(s.memo_text), '') AS MEMO_TEXT,
    CAST(9000000000000000000 AS UBIGINT)
        + md5_number_lower(concat_ws('|', s.filing, upper(s.tran_id))) % 100000000000000000 AS SUB_ID,
    s.line AS filed_code
FROM electronic_schedule_a AS s
JOIN electronic_filing AS e ON e.filing = s.filing AND e.day = s.day
JOIN raw_filing AS f ON f.source_record_id = s.filing
JOIN raw_missing AS m ON m.filing = s.filing AND m.tran_id = upper(s.tran_id)
WHERE s.entity IN ('IND', 'ORG')
QUALIFY row_number() OVER (PARTITION BY s.filing, upper(s.tran_id) ORDER BY s.line) = 1;

-- A memo line's parent (NEU-2275): one hop. A parent that is itself a memo line ends the chain, as
-- one the bulk files hold does, so the parent's own parent is never read. A row naming its own
-- TRAN_ID names no parent (4 rows in 2024). Built after `raw_recovered`: a parent the recovery adds
-- is a row of `indiv` as one the bulk files hold is, so its lines are its attribution and no gift
-- of their own (NEU-3285; Fairshake's $14,000,000 gift and its two $7,000,000 lines, counted
-- twice). A parent the recovery does not add (an entity that is neither IND nor ORG, a filing
-- left to the bulk files, a lump-sum line) is no row of `indiv`, and its lines stay a gift.
CREATE TEMP TABLE raw_memo_parent AS
SELECT
    child.filing,
    child.tran_id,
    NOT parent.is_memo
    AND NOT EXISTS (
        SELECT 1 FROM raw_bulk_key AS held
        WHERE held.FILE_NUM = child.filing AND held.TRAN_ID = child.back_ref
    )
    AND NOT EXISTS (
        SELECT 1 FROM raw_recovered AS added
        WHERE added.FILE_NUM = child.filing AND added.TRAN_ID = child.back_ref
    ) AS is_gift
FROM raw_schedule_a AS child
JOIN raw_schedule_a AS parent
    ON parent.filing = child.filing AND parent.tran_id = child.back_ref
WHERE child.is_memo
    AND child.back_ref IS NOT NULL
    AND child.back_ref <> child.tran_id
QUALIFY row_number() OVER (PARTITION BY child.filing, child.tran_id ORDER BY parent.line) = 1;

DROP TABLE raw_bulk_key;

DROP TABLE raw_schedule_a;
DROP TABLE raw_bulk_filing;

-- `indiv` and `oth`, as filed. The bulk views keep their rows as `*_bulk`.
ALTER VIEW indiv RENAME TO indiv_bulk;
ALTER VIEW oth RENAME TO oth_bulk;

CREATE VIEW indiv AS
SELECT
    bulk.* REPLACE (
        coalesce(correction.filed_amount, bulk.TRANSACTION_AMT) AS TRANSACTION_AMT
    ),
    filed.filed_code,
    false AS from_raw_filing
FROM indiv_bulk AS bulk
LEFT JOIN raw_correction AS correction
    ON correction.source = 'indiv' AND correction.SUB_ID = bulk.SUB_ID
LEFT JOIN raw_filed_code AS filed
    ON filed.source = 'indiv' AND filed.SUB_ID = bulk.SUB_ID
UNION ALL
SELECT
    CMTE_ID, AMNDT_IND, RPT_TP, TRANSACTION_PGI, IMAGE_NUM, TRANSACTION_TP, ENTITY_TP, NAME, CITY,
    STATE, ZIP_CODE, EMPLOYER, OCCUPATION, TRANSACTION_DT, TRANSACTION_AMT, OTHER_ID, TRAN_ID,
    FILE_NUM, MEMO_CD, MEMO_TEXT, SUB_ID, filed_code, true
FROM raw_recovered;

CREATE VIEW oth AS
SELECT
    bulk.* REPLACE (
        coalesce(correction.filed_amount, bulk.TRANSACTION_AMT) AS TRANSACTION_AMT
    ),
    filed.filed_code,
    false AS from_raw_filing
FROM oth_bulk AS bulk
LEFT JOIN raw_correction AS correction
    ON correction.source = 'oth' AND correction.SUB_ID = bulk.SUB_ID
LEFT JOIN raw_filed_code AS filed
    ON filed.source = 'oth' AND filed.SUB_ID = bulk.SUB_ID;
