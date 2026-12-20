"""The Form 3/3X line FEC files each `indiv` transaction type on (NEU-2193).

`fec_line(transaction_type, committee_type, memo_text, tran_id)` is a DuckDB macro: the line a
receipt or refund of that type goes on at a recipient of that `cm.CMTE_TP`, as FEC's summary files
total it, unless its `TRAN_ID` names another (below). The type's line is `type_line`, the
`fec_line` CASE of `docs/measurements/summary-files-2024.md` Q6, with two additions so that an
account's refunds go with its receipts: a hybrid PAC's 20Y is its non-contribution
account's (NEU-2192), and a national party's 40Y, 41Y and 42Y are its convention, headquarters and
recount accounts' (FEC: "Convention Account refund to an individual", and so on). The committee type
matters only there and for type 10, a hybrid PAC's (V, W) non-contribution account and line
11(a)(i) money anywhere else, and for type 24I, whose memo text decides it at a hybrid PAC
(below). A type it does not place, a blank one among them, is NULL.

A 10 or 10J whose `MEMO_TEXT` begins, after any characters that are not letters (`* `, `, `),
`NON-CONTRIBUTION ACCOUNT`, `NON CONTRIBUTION ACCOUNT` or `NONCONTRIBUTION ACCOUNT` is the
non-contribution account's at any committee type, whatever its `TRAN_ID` (NEU-2400). The filer
marked it so, and the cycle's `cm` can type a committee that keeps the account otherwise: 2024's
`cm` types DemocracyFirst PAC (C00808998) Q, and 2026's V. On 2024 the rule moves $2,180,673 of
individuals' and organizations' money at six committees typed Q, N or O, all of it filed on
Schedule A line 17 where the raw filing was read, and takes DemocracyFirst from 84.5 times FEC's
itemized figure to 3.3 (`docs/measurements/summary-files-2024.md` Q10k). Such a 10's refunds stay
`20 refunds`: 2024 has no 20Y naming the account at a committee not typed V or W. Rejected:
typing a committee by its latest cycle's `CMTE_TP`, which would put its money in the account in
cycles before it was a hybrid PAC.

A 24I is FEC's earmarked-intermediary-out code, which Q6 called an earmark's conduit side. Filers
write it on line 11(a)(i), mostly on their own receipts of earmarks through ActBlue, a hybrid
PAC's among them, except where a hybrid PAC writes it on line 17 for its non-contribution
account. Neither committee type tells the two apart: in 2024 two W committees filed their 151
($22,920) on line 17 and four V committees their 21 ($5,740) on 11(a)(i), but in 2026 three W
committees filed all 166 of theirs ($37,794) on 11(a)(i). The memo does: every line-17 24I's
`MEMO_TEXT` begins `* NON-CONTRIBUTION ACCOUNT`, and no other hybrid PAC's does
(`docs/measurements/summary-files-2024.md` Q10j, NEU-2207). So a hybrid PAC's 24I with that memo
goes where its 10 does, and every other 24I on line 11(a)(i).
An intermediary's 24I that its recipient itemized too is no contribution at all
(`sql/silver/04_contribution.sql`).

Where the type puts a row on a line a total counts, or on none, the filer's `TRAN_ID` can
place it elsewhere (NEU-2276). `indiv` types a super PAC's receipts 10 on every line and a
party's offsets 15, but many filers' software writes the Schedule A line into the ID
(`SA11C001`, `SA17.4313`). A `TRAN_ID` naming 11(b), 11(c), 12, 13, 14, 15, 16, 17 or Schedule L
puts the row on that line: lines 11(b) to 16 are other committees', transfers, loans and other
receipts on Form 3 and 3X alike, and 17 is other federal receipts on Form 3X. Not 17(a): Form 3P
files individuals' contributions on it, and its `TRAN_ID`s say `SA17A`. Measured on the 2024
build's `indiv` rows, the rule moves 71 committees toward FEC's itemized figure ($52.1M) and 39
away ($2.5M) (`docs/measurements/summary-files-2024.md` Q15g2); `oth` rows were not measured.
Every other line a type names stands whatever the `TRAN_ID` says: a party account, a hybrid PAC's
non-contribution account (whose 24Is are on line 17) or a 10 its memo puts there, a loan, a
transfer. The match is
case-sensitive, as Q15 measured it.

A receipt whose `MEMO_TEXT` names a cost coming back to the committee is no gift: a tax, vendor,
media, expense or fee refund, rebate or reimbursement (`PAYROLL TAX REFUND`, `VENDOR REFUND`), a
`REFUNDED EXPENSE`, or a refund, rebate or reimbursement of or for an expense, fees, a purchase or
a disbursement (`REFUND OF FEES`, `REIMBURSEMENT FOR DOMAIN PURCHASE`). `returned_cost(memo_text)`
says so, and where the type puts the row on line 11(a)(i), or places it nowhere, and its
`TRAN_ID` names no other line, it is on `15 other receipts`, the line a party files such money
on (NEU-2402). The Georgia Federal Elections Committee (`C00041269`) typed
two IRS payroll-tax refunds `15` from DEPARTMENT OF THE TREASURY, $853,654 with two smaller
rows on the filing, and counted them as an organization's gift. A memo naming a refund alone
says nothing: on 2024's counted 11(a)(i) rows it is almost always a gift the committee later
refunded (`CONTRIBUTION REFUNDED`, `REFUND TO BE ISSUED`, 37,434 rows, $19.1M), and a fee
refunded to a giver (`REFUND OF PROCESSING FEE BY CONDUIT`) is the giver's. On 2024 the rule
places 14 rows, $944,498, at seven committees, every one a refund or reimbursement of what the
committee paid (`docs/measurements/summary-files-2024.md` Q17). A non-contribution account's
row keeps its line: the rule moves no money between a hybrid PAC's accounts. Rejected: the
payer's name, which misses a state treasury and the IRS by name and would drop a real gift's
spelling.

Where a raw filing is read, the line the committee filed the row on wins (NEU-2404,
`placed_line`). A raw filing's Schedule A row carries its line (`SA17`, `SA11AI`) and the bulk
row's `FILE_NUM` and `TRAN_ID` find it (`sql/raw_receipt.sql`, where it is the row's `filed_code`).
The bulk files give no sign of it where a type, a memo and a `TRAN_ID` name no line: DemocracyFirst
PAC's two type-10 rows ($57,290, memo `REFUNDED EXPENSE`) are on line 17, and `fec_line` placed
them on 11(a)(i), then 15. Across 2024 `fec_line` and the filed line disagree on 12,767 rows
($223.3M) at 305 committees, mostly lines 11(c) and 17, and on 4,986 rows ($18.9M) at 204
committees the other way (`docs/spikes/raw-electronic-filings.md` Q8). The filed line is read as
`tran_id_line` reads a `TRAN_ID`, with 11(a)(i) added (`filed_line`): a line fundlens has no name
for (11(d), 17(a), 21) leaves `fec_line` standing, as does a row with no raw filing, where every
bulk rule above stands. Three things `placed_line` keeps: a hybrid PAC's non-contribution account
filed on line 17, where its filer writes it; a refund type filed on 11(a)(i), which stays
`20 refunds` since `committee_cycle` reads `refunds` off that line; and a candidate's own money
filed on 11(a)(i), which stays `11(d) candidate`. A non-contribution account's row filed on
11(a)(i) counts there (2024: 3,953 rows, $1.9M, at 20 committees; Q8b). Rejected: a hand override
of the two `SUB_ID`s, which fixes one committee and teaches nothing about the others, and a memo
rule keyed on `REFUNDED EXPENSE`, which two rows do not support.

Only the 11(a)(i) lines, a candidate's 15C and the refunds of either are in a `total_individual`
or a `total_from_organizations`; `sql/silver/04_contribution.sql` and
`sql/silver/08_organization_receipt.sql` mark the rest `is_other_line` (NEU-2205).
"""

import duckdb

TYPE_LINE = r"""
CREATE MACRO type_line(transaction_type, committee_type, memo_text) AS CASE
    WHEN transaction_type IN ('15', '15E', '15I', '15T', '11', '11J', '15Z') THEN '11(a)(i)'
    WHEN transaction_type IN ('10', '10J') THEN
        CASE
            WHEN committee_type IN ('V', 'W')
                OR regexp_matches(upper(memo_text), '^[^A-Z]*NON[- ]?CONTRIBUTION ACCOUNT')
                THEN 'non-contribution account'
            ELSE '11(a)(i)'
        END
    WHEN transaction_type = '24I' THEN
        CASE
            WHEN committee_type IN ('V', 'W')
                AND starts_with(upper(memo_text), '* NON-CONTRIBUTION ACCOUNT')
                THEN 'non-contribution account'
            ELSE '11(a)(i)'
        END
    WHEN transaction_type = '20Y' AND committee_type IN ('V', 'W') THEN 'non-contribution account'
    WHEN transaction_type = '15C' THEN '11(d) candidate'
    WHEN transaction_type IN ('16C', '16F', '16G', '16H', '16J', '16K', '16L', '16R')
        THEN '13 loans'
    WHEN transaction_type IN ('18G', '18J', '18K', '18L') THEN '12 transfers'
    WHEN transaction_type = '18U' THEN '11(c) unregistered committee'
    WHEN transaction_type = '18H' THEN '15 other receipts'
    WHEN transaction_type IN ('19', '19J') THEN 'electioneering'
    WHEN regexp_matches(transaction_type, '^3[012][A-Z]?$')
        THEN 'party account ' || left(transaction_type, 2)
    WHEN transaction_type IN ('40Y', '41Y', '42Y')
        THEN 'party account 3' || substr(transaction_type, 2, 1)
    WHEN regexp_matches(transaction_type, '^[24][0-9]Y$') OR transaction_type = '22Z'
        THEN '20 refunds'
END
"""


# The line a `TRAN_ID` names, by Q15g's `named_line2`; NULL where it names 11(a)(i), 11(d), 17(a)
# or none.
TRAN_ID_LINE = r"""
CREATE MACRO tran_id_line(tran_id) AS CASE
    regexp_extract(tran_id, '^SA(11AI|11A1|11B|11C|11D|12|13|14|15|16|17A|17|SL)', 1)
    WHEN '11B' THEN '11(b) party committees'
    WHEN '11C' THEN '11(c) other committees'
    WHEN '12' THEN '12 transfers'
    WHEN '13' THEN '13 loans'
    WHEN '14' THEN '14 other receipts'
    WHEN '15' THEN '15 other receipts'
    WHEN '16' THEN '16 other receipts'
    WHEN '17' THEN '17 other receipts'
    WHEN 'SL' THEN 'Schedule L Levin funds'
END
"""

# Whether a receipt's memo names a cost coming back to the committee, not a gift (NEU-2402).
RETURNED_COST = r"""
CREATE MACRO returned_cost(memo_text) AS coalesce(
    regexp_matches(
        upper(memo_text),
        '(TAX|VENDOR|MEDIA|EXPENSE|FEES?) (REFUND|REBATE|REIMBURSEMENT)'
            || '|REFUNDED (EXPENSE|FEES)'
            || '|(REFUND|REBATE|REIMBURSEMENT)S? (OF|FOR) [^;.,]{0,40}'
            || '(EXPENSE|FEES|PURCHASE|DISBURSEMENT)'
    ),
    false
)
"""

FEC_LINE = r"""
CREATE MACRO fec_line(transaction_type, committee_type, memo_text, tran_id) AS CASE
    -- A type the type rule does not place (NULL) counts, so its TRAN_ID may place it too.
    WHEN tran_id_line(tran_id) IS NOT NULL
        AND coalesce(type_line(transaction_type, committee_type, memo_text), '11(a)(i)')
            IN ('11(a)(i)', '11(d) candidate', '20 refunds')
        THEN tran_id_line(tran_id)
    WHEN returned_cost(memo_text)
        AND coalesce(type_line(transaction_type, committee_type, memo_text), '11(a)(i)')
            = '11(a)(i)'
        THEN '15 other receipts'
    ELSE type_line(transaction_type, committee_type, memo_text)
END
"""

# The line a raw filing's Schedule A row names (`SA11AI`, `SA17`, `SASL1A`), in `fec_line`'s
# words; NULL for a line with no name there (11(d), 17(a), a Form 3P's lines, 21), which leaves
# `fec_line` standing (NEU-2404).
FILED_LINE = r"""
CREATE MACRO filed_line(filed_code) AS CASE
    WHEN regexp_matches(filed_code, '^SA11A[I1]') THEN '11(a)(i)'
    ELSE tran_id_line(filed_code)
END
"""

# The line a row is on where its raw filing is read: the filed line, with the two exceptions the
# module docstring gives. `filed_code` is NULL where no raw filing is read.
PLACED_LINE = r"""
CREATE MACRO placed_line(transaction_type, committee_type, memo_text, tran_id, filed_code) AS CASE
    WHEN filed_line(filed_code) IS NULL
        THEN fec_line(transaction_type, committee_type, memo_text, tran_id)
    WHEN filed_line(filed_code) = '17 other receipts'
        AND fec_line(transaction_type, committee_type, memo_text, tran_id)
            = 'non-contribution account'
        THEN 'non-contribution account'
    WHEN filed_line(filed_code) = '11(a)(i)'
        AND fec_line(transaction_type, committee_type, memo_text, tran_id)
            IN ('11(a)(i)', '11(d) candidate', '20 refunds')
        THEN fec_line(transaction_type, committee_type, memo_text, tran_id)
    ELSE filed_line(filed_code)
END
"""


def register(con: duckdb.DuckDBPyConnection) -> None:
    """Make `placed_line`, `fec_line`, `returned_cost`, and the `filed_line`, `type_line` and
    `tran_id_line` they read, macros on `con`."""
    for macro in (TYPE_LINE, TRAN_ID_LINE, RETURNED_COST, FEC_LINE, FILED_LINE, PLACED_LINE):
        con.execute(macro)
