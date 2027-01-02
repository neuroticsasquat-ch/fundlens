# Changelog

Every change to the dataset's tables or columns, newest first: a table or column added, dropped,
renamed or retyped, or a column whose meaning changed. Each entry is dated by the change's merge
and reaches the bucket with the next snapshot. Each table's schema is at `schema/<table>.json`.

## 2027-01-02 — Massachusetts' spending

No column added or dropped, and no federal row changes. `operating_expenditure` has files under
`jurisdiction=MA/` for 2024 and 2026, listed in `manifest.json` under `jurisdictions.MA.tables`. Their
rows are payments Massachusetts' committees reported, with the federal columns. Sum only the rows where
`counted` is true: the others are a committee's own money moved between accounts, and its independent
expenditures, which are in no table yet. A state's rows have no sub-items. The README's
[Massachusetts](README.md#massachusetts) section says which reports they come from. A cycle has them
from its first build after the change.

## 2026-12-31 — Massachusetts' ballot measures

Three new tables, which only states have. `ballot_measure` is each question put to a state's voters,
`ballot_measure_committee` the committees for and against it, and `ballot_measure_spending` what
anyone else spent on it. They have files under `jurisdiction=<ST>/` alone, and `manifest.json` lists
them under `jurisdictions.<ST>.tables` and not under `tables`. The README's
[Massachusetts](README.md#massachusetts) section says where they come from. No other table changes. A
cycle has them from its first build after the change.

## 2026-12-31 — Massachusetts' gifts have donors

No column added or dropped, and no federal `contribution` row changes. `contribution.donor_id` is no
longer null throughout Massachusetts' files: most gifts are given to a donor, one with federal giving
where the two look like the same person, else one of its own. It stays null where the donor's records
do not look like one person's (they hold more than one middle initial), or where the giver matched a
donor that does not share their first name, last name and ZIP code. `contributor.donor_id` is filled
and left null in the same way. A sample of the joins was labelled by language models first, and the
[methodology page](https://fundlens.org/methodology) gives the result. So:

- `donor.total_all_cycles` counts a donor's Massachusetts giving too, and `total_federal` does not.
  `first_cycle`, `last_cycle` and `contributor_key_count` count both.
- `donor` and `crosswalk` have rows for donors and contributor keys seen only in Massachusetts. A
  contributor key seen only there that was not joined to the donor it matched is in neither. One
  `crosswalk` does hold can still have gifts in Massachusetts with no `donor_id`, and a donor with no
  other gifts then has no `donor` row.
- The state's `contribution` files are now split by donor, as the federal ones are, so there are up
  to 256 a cycle: read the paths from `manifest.json`. A row with no donor is in the file its
  contributor key hashes to.

The first snapshot after the change is published has it.

## 2026-12-29 — a joined donor keeps their federal name

No column added or dropped, and no value changes: no state gift is joined to a donor yet. Once one
is, `donor`'s display columns (`display_name`, `employer`, `occupation`, `city`, `state`, `zip5`)
come from the donor's federal contributions and attributions wherever one of them reports the
column, and from their state contributions only where none does.

## 2026-12-28 — Massachusetts, 2024 and 2026

The first state files, under `jurisdiction=MA/`: the first snapshot whose `manifest.json` lists `MA`
under `jurisdictions` has them. No column added or dropped, and no federal row changes. They hold
receipts: no donors yet, so `donor_id` is null, and no spending. The README's
[Massachusetts](README.md#massachusetts) section says what each table holds.

## 2026-12-26 — a state's reported totals

No column added or dropped, and no federal row changes. In a state's `reported_total` files,
`source_file` is the kinds of report the figures are from (`year_end`, `bank`, `periodic`),
`individual_unitemized` is all the money itemized to no giver, and a figure its regulator does not
report is null. The README's [Massachusetts](README.md#massachusetts) section says how the reports
are added up. No state's files are published yet.

## 2026-12-26 — a state's receipts

No column added or dropped, and no federal row changes. In a state's `contribution`,
`committee_transfer` and `organization_receipt` files, `transaction_type` is its regulator's record
type and a refund is negative whatever sign it was filed with. Where the table has them,
`report_type` and `file_num` are the regulator's report type and report id, and `entity_type` is
null. The README's
[Massachusetts](README.md#massachusetts) section lists the record types in each table. No state's
files are published yet.

## 2026-12-25 — `candidate.on_ballot` added, and a state's races

**`candidate.on_ballot` added**, an additive change: in a state's files, whether its regulator marks
the candidate as on the ballot for the race in `race_id`. It is null in every federal row, and a
cycle built before the change has no such column: read it as null.

In a state's files `race.race_id` is `<ST>-{cycle}-{office}-{district}[-special]`, and `race.slug` is
the path of the race's page. The README's [Massachusetts](README.md#massachusetts) section says which
races there are. No state's files are published yet.

## 2026-12-25 — a state's committee types and offices

No column added or dropped, and no federal row changes. In a state's files `committee.type` and
`candidate_committee_link.committee_type` may be `CAND`, `BM` or `SF`, kinds the FEC has no code
for; `candidate.office` may be a word (`mayor`); and `candidate.district` is the regulator's code.
The README's [Massachusetts](README.md#massachusetts) section lists them. No state's files are
published yet.

## 2026-12-25 — state files, and `donor.total_federal`

**State files.** A state's tables are at `<table>/jurisdiction=<ST>/cycle=<c>/`, from that state's
first build. Federal paths do not change, so `<table>/cycle=*/` reads the rows it always did. In
`manifest.json` a state's files are under `jurisdictions.<ST>`, apart from `tables`, which stays
federal. No state's files are published yet.

**`donor.total_federal` added**, and **a changed meaning** on `donor.total_all_cycles`: a donor's
total includes state giving once a state's contributors are joined to donors. `total_federal` is
the federal part of it. Until then the two are equal. `donor.parquet` and `crosswalk.parquet` are
shared by every jurisdiction.

## 2026-12-23 — a `debt`'s `balance` is every line of its latest report

No column added or dropped; **a changed meaning** on `debt`'s `balance`. A report can list one debt,
the same creditor and purpose, on several Schedule D lines, and the row held the balance of one of
them. It is now their sum. No row is added or dropped. In 2024's live build, 2,555 of 15,988 debts
have more than one line, and $17.6M of $165.6M was missing. A cycle built before this change keeps
the one line until it is rebuilt.

## 2026-12-23 — `loan` and `debt` hold only what the committee owes

No column added or dropped; **a changed meaning** on both tables' rows. Schedules C and D also list
the loans a committee made and the debts owed to it (line 9, or 11 on a Form 3P), and `loan` and
`debt` held them as money the committee owes, a loan it made naming the borrower as `lender_name`.
Neither is a row now. The counts in the two entries of 2026-12-20 below included them. A cycle
built before this change still has those rows until it is rebuilt.

## 2026-12-21 — `raw_filing` holds paper filings

No column added or dropped. `raw_filing` now holds the paper filings since 2019 that the FEC's
bulk files name and its electronic-filing archive lacks, beside the electronic ones: a row for
each, its `format_version` starting with `P` (`P3.4`) and its `amends_file_num` null, since a paper
filing's header names no filing it amends. A paper Form 3, 3X or 3P is in the chain of its
committee's electronic report with the same coverage end (`chain_root_file_num`), and `counted`
marks it when it is the latest, so a report amended on paper no longer counts the electronic
original (2024: 144 committees, $4.0M). Filter `counted` as before. A cycle built before this
change has no paper row until the backfill rebuilds it.

## 2026-12-20 — `bundler` added

One table, an additive change: `bundler`, each lobbyist or registrant a committee's Form 3L report
names as having bundled contributions to it, from 2008 on, a row for each line of each counted
report, as `schema/bundler.json` describes it (2024: 502 rows, $53.2M). A report lists what was
bundled in its own period and restates none, so a bundler named on two reports is two rows. Never
add `amount` to a receipt total or to a `contribution` amount: every bundled gift is already a
contribution. A cycle built before the table existed has no file of it until the backfill rebuilds
it: read a table's cycles from `manifest.json`.

## 2026-12-20 — `debt` added

One table, an additive change: `debt`, each debt a committee's filings list on Schedule D from
2008 on, once, at its balance on the last report of the cycle that lists it, with its creditor and
purpose, as `schema/debt.json` describes it. A report restates every debt still owed, so never sum
Schedule D's lines: one row here is one debt (2024: 16,153 debts, where its counted reports carry
110,701 lines). A debt is as filed, nothing dropped or corrected. Never add `balance` to a receipt
or spending total, nor across cycles: a debt owed over several cycles has a row in each, so sum
one cycle's `balance`. A cycle built before the table existed has no file of it until the
backfill rebuilds it: read a table's cycles from `manifest.json`.

## 2026-12-20 — `loan` added

One table, an additive change: `loan`, each loan a committee's filings list on Schedule C from
2008 on, once, at its balance on the last report of the cycle that lists it, with its lender,
terms and guarantors, as `schema/loan.json` describes it. A report restates every loan still owed,
so never sum Schedule C's lines: one row here is one loan (2024: 10,313 loans, where its counted
reports carry 59,829 lines). Never add `original_amount` or `balance` to a receipt total either:
the loan's receipt is already in `organization_receipt` and `contribution` (transaction types 16C
to 16R) and in the committee's reported totals. A loan owed over several cycles has a row in each,
so sum one cycle's `balance`. A cycle built before the table existed has no file of it until the
backfill rebuilds it: read a table's cycles from `manifest.json`.

## 2026-12-19 — `fec_line` is the line the committee filed, where its filing is read

No column added; **a changed meaning** on `contribution.fec_line` and `organization_receipt.fec_line`
(and so on `is_other_line`, `is_non_contribution_account` and the committee totals they feed).
Where a committee's own filing is read, a row's `fec_line` is the line that filing puts it on, in
place of the line inferred from the row's type, memo and transaction id: a type-10 receipt filed on
line 17 is `17 other receipts`, `is_other_line` true, and in no `total_individual` or
`total_from_organizations`. On 2024 the two disagreed on 12,767 rows ($223.3M) at 305 committees,
mostly lines 11(c) and 17, and the other way on 4,986 rows ($18.9M) at 204. A hybrid PAC's
non-contribution account stays one where it is filed on line 17; a row of it filed on line 11(a)(i)
counts there (2024: 3,953 rows, $1.9M, at 20 committees). A cycle with no filing read keeps
the inferred line. A cycle built before the change has the inferred line throughout.

## 2026-12-19 — `contribution.from_raw_filing` and `organization_receipt.from_raw_filing` added; amounts in cents

One column on each of two tables, an additive change: `from_raw_filing`, true for a row the FEC's
bulk files lack and fundlens read from the committee's own filing. It adds Schedule A rows of the
itemized lines, and whole reports, the bulk files omit (2024: 2.6M rows, $293M, and 394 reports,
$126M, measured), so a committee's `total_individual` can rise, and a cycle's rows can number more
than the bulk files' by that many. A recovered row's `source_record_id` is made, not FEC's: above
9e18, and the same on every build. **A changed meaning:** where a committee's own filing is read,
`amount` is the filed amount, with its cents, in place of the bulk file's whole dollars, and the
filed sign on an itemized line; a cycle with no filing read keeps whole dollars. A cycle built
before the change has no column: read it as null, nothing recovered.

## 2026-12-19 — `raw_filing` added

One table, an additive change: `raw_filing`, one row per electronic filing in the FEC's
electronic-filing archive from 2008 on, with its committee, form, coverage and amendment chain, as
`schema/raw_filing.json` describes it. Filter `counted` to keep the latest filing of each chain
(and, for one committee's F3, F3X and F3P, the later of two chains ending on the same coverage
end); an amendment replaces the filing it amends whole, so never sum across a chain. A cycle built
before the table existed has no file of it until the backfill rebuilds it: read a table's cycles
from `manifest.json`.

## 2026-11-25 — `leadership_pac`, `lobbyist_pac` and `bundling_report` added

Three tables, an additive change, each from 2010 on, as their schemas describe them:
`leadership_pac`, each leadership PAC the FEC lists for a cycle, with its sponsor and, where
fundlens can tell it, the sponsor's candidate id; `lobbyist_pac`, each committee run by a
registered lobbyist or lobbying registrant in a cycle; and `bundling_report`, each lobbyist
bundling report (Form 3L), amendments included. Sum `bundling_report.amount`, never its two filed
amounts, and never add it to `contribution`: every bundled gift is already a contribution. A cycle
built before the tables existed has no files of them until the backfill rebuilds it: read a
table's cycles from `manifest.json`.

## 2026-11-24 — `independent_expenditure.communication_type` and `communication_class` added

Two columns, an additive change: a communication cost's (`kind = 'communication_cost'`) type and
class, as filed on the FEC's communication costs file, joined to the `pas2` row of the same
`SUB_ID`. That file adds no rows and no money: every communication cost is still `pas2`'s, its
amount and side included. Both are null on every other kind, on a communication cost that file
lacks, and before 2010. A cycle built before the change has neither column: read both as null.

## 2026-11-24 — `electioneering_communication` added

One table, an additive change: `electioneering_communication`, every electioneering
communication from 2010 on, one row per candidate a disbursement names, from the FEC's
electioneering communications file, as `schema/electioneering_communication.json` describes it.
Sum `amount`, each candidate's share, never `disbursement_amount`. A row has no side, and a report
a later one restates may be counted twice. A cycle built before the table existed has no files of
it until the backfill rebuilds it: read a table's cycles from `manifest.json`.

## 2026-11-24 — `independent_expenditure` adds the 24/48-hour file's rows and four columns

Rows, four columns and one retyping:

- **Rows.** From 2010, the table also holds independent expenditures from the FEC's 24/48-hour
  file that no periodic report holds yet: a spender's estimates dated after its last periodic
  report, and the spending of a spender with no `pas2` independent expenditure that reports
  some, screened against what it reports. Each is `kind = 'ie'`. Such a row leaves the table once
  a periodic report restates it.
- **`source_record_id` is text** (a breaking change): a `pas2` row's is its `SUB_ID`'s digits, as
  before but as a string, and a 24/48-hour row's is `<file_num>:<tran_id>`. A cycle built before
  the change still holds integers until the backfill rebuilds it: read the column as text.
- **Four columns added**, an additive change: `source_file` (`pas2` or `ie_24_48`), `payee_name`,
  `purpose` and `dissemination_date`. `support_oppose` is null on a 24/48-hour row whose filer
  gave no side, and `transaction_type` on every 24/48-hour row. A cycle built before the change
  has none of the four columns: read `source_file` as `pas2` and the rest as null.

## 2026-11-24 — `operating_expenditure.is_in_kind` reads crypto received and in-kind gifts made

One column's meaning, a change to its values only: `is_in_kind` is now also true for
cryptocurrency a committee was given and reported as spending naming the giver
(`… USDC RECEIVED, NOT LIQUIDATED`), and no longer true for a payment for an in-kind contribution
the committee made or pays ahead for (`IN-KIND CONTRIBUTION MADE: POLLING`, `ADVANCE PAYMENT FOR
… IN-KIND CONTRIBUTIONS`). `counted` does not change. A cycle built before the change keeps the
old values until the backfill rebuilds it.

## 2026-11-21 — `operating_expenditure.spending_category` and `category_source` filled

Two columns' meaning, a change to their values only: `spending_category` now holds what each
payment bought, one of fifteen categories, read from the purpose the filer wrote, else from the
FEC's category code where it is one of the six filers use reliably, else `other`;
`category_source` says which (`purpose_rule`, `fec`, `unclassified`). A cycle built before the
change has both null until the backfill rebuilds it.

## 2026-11-21 — `operating_expenditure` added

One table, an additive change: `operating_expenditure`, every payment a committee itemized from
2004 on, from the FEC's operating expenditures file, as `schema/operating_expenditure.json`
describes it. Sum only rows where `counted` is true. `spending_category` and `category_source`
are null until a later change fills them. A cycle built before the table existed has no files of
it until the backfill rebuilds it: read a table's cycles from `manifest.json`.

## 2026-11-20 — `organization_receipt.is_returned_cost` added

One column, an additive change: `organization_receipt.is_returned_cost`, true when a receipt's
memo names a cost coming back to the committee (a tax, vendor or expense refund, rebate or
reimbursement), not a gift. Such a row's `fec_line` is now `15 other receipts`, and its
`is_other_line` true, where its type had put it on `11(a)(i)`; a non-contribution account's keeps
its line. The same rule moves a `contribution` row so. A cycle built before the change has no such column: read it as false.

## 2026-11-18 — `reported_total` and `candidate_reported_total` added

Two tables, an additive change: `reported_total`, each committee's reported totals per cycle
from the FEC's summary files (`committee_summary` from 2008, `webk` 1996–2006), and
`candidate_reported_total`, each candidate's before 2008 from `weball`, as
`schema/reported_total.json` and `schema/candidate_reported_total.json` describe them. A cycle
built before they existed has no files of them until the backfill rebuilds it: read a table's
cycles from `manifest.json`.

## 2026-11-18 — v1

The first public schema: `contribution`, `contributor`, `donor`, `crosswalk`, `committee`,
`candidate`, `candidate_committee_link`, `race`, `committee_transfer`, `organization_receipt` and
`independent_expenditure`, as `schema/` describes them.
