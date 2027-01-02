# fundlens dataset

Federal campaign-finance money for every cycle since 1980, from the FEC's bulk files, as open
Parquet files: contributions, committees, candidates, races, committee transfers, organizations'
gifts, independent expenditures, electioneering communications, committees' spending, the
totals committees report, leadership PACs, lobbyist-run PACs, lobbyist bundling reports and the electronic filings behind them, with
**individual donors resolved** across the name, employer and address variants they are reported
under. It is the data behind [fundlens.org](https://fundlens.org). State money is published
beside it, in [files of its own](#states).

Served from `https://data.fundlens.org/v1/`. License: [CC BY 4.0](LICENSE). Read the
[notice on contributor information](#notice-contributor-information-and-the-fec) before you use
it.

## What is in it

| Table | One row per | Files |
|---|---|---|
| `contribution` | itemized contribution from an individual to a committee, with its `donor_id` | `contribution/cycle=<c>/*.parquet` |
| `contributor` | contributor key (a unique normalized name, ZIP5, employer and occupation) seen in a cycle | `contributor/cycle=<c>/*.parquet` |
| `donor` | resolved donor, across every cycle | `donor.parquet` |
| `crosswalk` | contributor key, with the donor it is resolved to | `crosswalk.parquet` |
| `committee` | committee registered with the FEC in a cycle | `committee/cycle=<c>/*.parquet` |
| `candidate` | candidate registered with the FEC in a cycle | `candidate/cycle=<c>/*.parquet` |
| `candidate_committee_link` | link between a candidate and a committee in a cycle | `candidate_committee_link/cycle=<c>/*.parquet` |
| `race` | contest for one seat in one cycle | `race/cycle=<c>/*.parquet` |
| `committee_transfer` | committee's money to another committee or a candidate | `committee_transfer/cycle=<c>/*.parquet` |
| `organization_receipt` | itemized gift to a committee from an organization | `organization_receipt/cycle=<c>/*.parquet` |
| `independent_expenditure` | expenditure for or against a candidate | `independent_expenditure/cycle=<c>/*.parquet` |
| `reported_total` | committee's own reported totals for a cycle (from 1996) | `reported_total/cycle=<c>/*.parquet` |
| `candidate_reported_total` | candidate's own reported totals for a cycle, before 2008 | `candidate_reported_total/cycle=<c>/*.parquet` |
| `operating_expenditure` | payment a committee itemized as spending (from 2004), counted or not | `operating_expenditure/cycle=<c>/*.parquet` |
| `electioneering_communication` | electioneering communication's share for one candidate (from 2010) | `electioneering_communication/cycle=<c>/*.parquet` |
| `leadership_pac` | leadership PAC in a cycle, with its sponsor (from 2010) | `leadership_pac/cycle=<c>/*.parquet` |
| `lobbyist_pac` | committee run by a lobbyist or registrant in a cycle (from 2010) | `lobbyist_pac/cycle=<c>/*.parquet` |
| `bundling_report` | lobbyist bundling report (Form 3L) a committee filed, amendments included (from 2010) | `bundling_report/cycle=<c>/*.parquet` |
| `raw_filing` | filing in the FEC's electronic archive (from 2008) or on paper (since 2019), with the filing that counts per amendment chain marked | `raw_filing/cycle=<c>/*.parquet` |
| `loan` | loan a committee's filings list on Schedule C, once, at its latest balance of the cycle (from 2008) | `loan/cycle=<c>/*.parquet` |
| `debt` | debt a committee's filings list on Schedule D, once, at its latest balance of the cycle (from 2008) | `debt/cycle=<c>/*.parquet` |
| `bundler` | lobbyist or registrant a committee's Form 3L report names as having bundled contributions, a row for each report (from 2008) | `bundler/cycle=<c>/*.parquet` |

Three more tables hold ballot measures, which only states have, so their files are all under
[`jurisdiction=<ST>/`](#states):

| Table | One row per | Files |
|---|---|---|
| `ballot_measure` | question put to a state's voters | `ballot_measure/jurisdiction=<ST>/cycle=<c>/*.parquet` |
| `ballot_measure_committee` | committee on one side of a measure | `ballot_measure_committee/jurisdiction=<ST>/cycle=<c>/*.parquet` |
| `ballot_measure_spending` | payment for or against a measure by a spender that is not one of its committees | `ballot_measure_spending/jurisdiction=<ST>/cycle=<c>/*.parquet` |

Every column of every table is described in its JSON Schema, `schema/<table>.json` (for
example [`schema/contribution.json`](schema/contribution.json)), and every change to them is in
the [changelog](CHANGELOG.md). Beside the tables, a snapshot holds
`overrides.yaml`, the hand-reviewed merges and splits of donors applied after resolution, and
`manifest.json`. The paths above are federal; a state's are under [States](#states).

A few things to know before you add anything up:

- **An earmark counts once.** A contribution through a conduit (ActBlue, WinRed) is its final
  recipient's row, with the conduit in `conduit_committee_id`; the conduit's own side is left
  out.
- **Refunds are negative.** A refund of a contribution or an organization's gift is negative
  whatever sign it was filed with; corrections are kept, and both net out in a sum.
- **Some rows are outside a committee's individual total**: a candidate's own money
  (`is_self_funding`), a hybrid PAC's non-contribution account (`is_non_contribution_account`)
  and money filed on another line of the FEC form (`is_other_line`). They are kept, and the
  donors' own. An organization receipt whose memo names a cost coming back to the committee, a
  tax or vendor refund, is no gift at all (`is_returned_cost`), on another line too.
- **`committee_transfer` holds both sides of many gifts.** Sum one `side` only.
- **A reported total is never added to `contribution` amounts.** `reported_total` and
  `candidate_reported_total` hold the FEC's own cycle-to-date figures, as filed: they already
  include the itemized money the other tables itemize. Compare the two; don't sum them.
- **Tell `independent_expenditure`'s kinds apart by `kind`.** Only `kind = 'ie'` is independent
  expenditure. A row with `source_file = 'ie_24_48'` is a 24- or 48-hour report's estimate, and
  leaves the table when a periodic report restates it, so its `source_record_id` is not stable
  from one snapshot to the next. A communication cost is counted once, from `pas2`; the FEC's
  communication costs file only adds its `communication_type` and `communication_class`. Outside
  spending is never to be added to `contribution` amounts.
- **Sum `electioneering_communication`'s `amount`, never `disbursement_amount`.** A disbursement
  naming several candidates is one row per candidate, each with the FEC's equal share in
  `amount`; `disbursement_amount` is the whole disbursement, on each of its rows. A row has no
  side: the filing does not say whether the ad is for or against the candidate. The FEC's file
  shows no amendment, so a report a later one restates may be counted twice (0.36% of 2024's
  dollars). Outside spending is never to be added to `contribution` amounts.
- **Sum `bundling_report`'s `amount`, never `period_amount` or `semi_annual_amount`.** The two
  filed amounts repeat each other: a six-month report restates its quarters, and the half-year
  amount restates both. An amended report is kept and marked `is_superseded`, and adds 0. Every
  bundled gift is already an individual's contribution, so a bundled amount is never to be added
  to `contribution` amounts, nor to any other receipt. No row names a bundler or a donor.
- **One `loan` row is one loan, never one report line.** Every report restates the loans still
  owed, so Schedule C's lines overstate them 5.6 times; only money the committee borrowed is a row,
  not a loan it made. The row is at its balance on the last report of the cycle that lists it. A
  loan owed over several cycles has a row in each, so sum one cycle's `balance`, never several
  cycles'. A loan is never to be added to `contribution` or
  `organization_receipt` amounts, nor to any receipt: its receipt is already in them and in the
  reported totals. `is_candidate_loan` marks a candidate's own money lent to the campaign.
- **One `debt` row is one debt, never one report line.** Every report restates the debts still
  owed, so summing Schedule D's lines overstates them several times over; only money the committee
  owes is a row, not a debt owed to it. The row is at its balance on the last report of the cycle
  that lists it, the sum of that report's lines for the debt. A debt owed over several cycles has a
  row in each, so sum one cycle's `balance`, never several cycles'. A debt is as filed: one filer's
  debts to its own candidate are in the table, and no figure here corrects them. Never add a debt
  to a receipt or spending total.
- **A `bundler` row is a report's line, and its `amount` is in no total.** Form 3L lists what was
  bundled in its own period and restates none, so a bundler named on two reports has two rows, and
  summing a committee's rows is its bundlers' total. Each gift bundled is already a row of
  `contribution`: never add `amount` to a receipt total or a `contribution` amount, nor to
  `bundling_report`'s `amount`, the same money as the reports' own totals. No row names the gifts
  or the donors, and a bundler is not linked to `lobbyist_pac` or to a resolved donor.
- **A leadership PAC's money is its own.** `leadership_pac.sponsor_candidate_id` links a PAC to
  its sponsor; never add the PAC's money to the sponsor's.
- **Organizations are not resolved.** Their gifts are grouped by `organization_key`, the
  normalized name.
- **Sum `operating_expenditure` only where `counted` is true.** A sub-item, a card bill's charge
  or a reimbursement's receipt, is shown under the payment it itemizes
  (`parent_source_record_id`) and never added to it. `payee_key` is a normalized name, not an id:
  payees are grouped by it, never resolved. Spending is never to be added to `contribution`
  amounts, nor to any other receipt. `spending_category` is fundlens's reading of the purpose,
  not the FEC's code (`fec_category` holds that, as filed); `category_source` says which rule
  gave it. Both are null in a build made before fundlens classified spending.
- **Never add ballot measures together.** A committee on several measures has a
  `ballot_measure_committee` row for each, and its money is not split between them. Within one
  measure, a side's money is its committees' receipts and, apart from them, its
  `ballot_measure_spending`.
- A `cycle=<c>` directory is a Hive partition. `contributor`'s files hold no cycle column of
  their own: read it from the path, as DuckDB does, adding a `cycle` column.

## How it is built

A weekly batch run downloads the FEC's bulk files for the current cycle, transforms them into
these tables, resolves contributors into donors and publishes the result to fundlens.org.
Historical cycles are built once and frozen. Resolution links contributor keys into donors by
probabilistic record linkage (Splink), then applies the reviewed overrides; the crosswalk keeps a
donor's `donor_id` stable from week to week, so an id changes only when a donor is merged or
split. Resolution is scored against DIME (Bonica, Stanford): `manifest.json` gives the pairwise
`precision` and `recall`. The code is at
[github.com/neuroticsasquat-ch/fundlens](https://github.com/neuroticsasquat-ch/fundlens), MIT.

## Snapshots

A snapshot is taken weekly, after the Sunday run, at `v1/<YYYY-MM-DD>/`. The newest 8 are kept.
`v1/latest/` is a copy of the newest.

Each snapshot's `manifest.json` lists its live build per cycle, every file with its size and
SHA-256, each table's row count, and the resolution scores (null until the live model is scored).
`cycles` and `tables` are federal (with `donor` and `crosswalk`, which are shared);
`jurisdictions` has each state's own. Paths in it
are relative to the snapshot, so they hold for `latest/` too. A table added to the dataset
recently may have no files for a cycle not yet rebuilt since: the manifest lists exactly the files
that exist, so read a table's cycles from its files, not from `cycles`. Abridged, with made-up
values:

```json
{
  "snapshot_date": "2026-11-22",
  "build_id": "20261122T030000Z",
  "cycles": {"2024": "20261122T030000Z"},
  "tables": {"race": {"rows": 470, "files": [{"path": "race/cycle=2024/part-0000.parquet", "sha256": "…", "bytes": 9876}]}},
  "jurisdictions": {},
  "overrides": {"path": "overrides.yaml", "sha256": "…", "bytes": 1234},
  "precision": 0.97,
  "recall": 0.95,
  "license": "CC BY 4.0",
  "attribution": "fundlens (fundlens.org), CC BY 4.0"
}
```

`latest/` is refreshed in place, so while it is being copied a reader can see parts of two
snapshots. For an exact read, read a dated snapshot, or the files `latest/manifest.json` lists.

## Reading it

The files are served over plain HTTPS. HTTPS has no directory listing, so a `*.parquet` glob
does not work: list the files from `manifest.json`. In DuckDB, every 2024 contribution:

```sh
duckdb -c "
SET VARIABLE files = (
  SELECT list('https://data.fundlens.org/v1/latest/' || f.path)
  FROM (SELECT unnest(tables.contribution.files) AS f
        FROM read_json('https://data.fundlens.org/v1/latest/manifest.json'))
  WHERE f.path LIKE 'contribution/cycle=2024/%');
SELECT count(*) AS contributions, sum(amount) AS dollars
FROM read_parquet(getvariable('files'));
"
```

In pandas (with pyarrow) or polars:

```python
import json, urllib.request
import pandas as pd
import polars as pl

base = "https://data.fundlens.org/v1/latest/"
manifest = json.load(urllib.request.urlopen(base + "manifest.json"))
races = [base + f["path"] for f in manifest["tables"]["race"]["files"]]

donors = pd.read_parquet(base + "donor.parquet")  # one file
races_pd = pd.concat(pd.read_parquet(url) for url in races)  # pandas
races_pl = pl.read_parquet(races)  # polars
```

A per-IP rate limit applies to `data.fundlens.org`. A query that reads many files at once, a
whole cycle of contributions for one, can reach it. For work across a whole table or the whole
dataset, download the files once and read them locally. With `curl` and `jq`, checking every
file against the manifest:

```sh
base=https://data.fundlens.org/v1/latest
curl -fsS -o manifest.json "$base/manifest.json"
jq -r '(.tables, .jurisdictions[]?.tables | .[].files[].path), .overrides.path' manifest.json |
while read -r path; do
  curl -fsS --retry 5 --create-dirs -o "$path" "$base/$path"
done
jq -r '((.tables, .jurisdictions[]?.tables | .[].files[]), .overrides) | "\(.sha256)  \(.path)"' \
  manifest.json | sha256sum -c --quiet
```

## States

A state's files sit beside the federal ones, under `jurisdiction=<ST>/`:

```
contribution/cycle=2024/…                    federal
contribution/jurisdiction=MA/cycle=2024/…    Massachusetts
```

So `contribution/cycle=*/*.parquet` reads federal rows only. `manifest.json` lists a state's
files under `jurisdictions.<ST>.tables`, and its live build per cycle under
`jurisdictions.<ST>.cycles`. A state has files only for the tables its regulator's data fills.

To read every jurisdiction at once, download the files as above and read the table's whole
directory:

```sql
SELECT jurisdiction, count(*) AS contributions, sum(amount) AS dollars
FROM read_parquet('contribution/**/*.parquet', hive_partitioning = false, union_by_name = true)
GROUP BY jurisdiction;
```

The columns are the federal ones. A state's committee and candidate ids are
`<ST>-<the regulator's id>` (`MA-15637`), and its `donor_id` is null until fundlens has checked
that its contributors can be joined to donors, and after that on the gifts of a giver it would not
join. `donor.parquet` and `crosswalk.parquet` are shared: `donor.total_all_cycles` then counts state
giving too, and `total_federal` does not.

### Massachusetts

Cycles 2024 and 2026, in every snapshot whose `manifest.json` lists `MA` under `jurisdictions`.
Most `contribution` rows have a `donor_id`. It is null where the donor's records do not look like one
person's (they hold more than one middle initial), where the giver matched a donor that does not share
their first name, last name and ZIP code, and in every row of a snapshot from before Massachusetts'
givers were joined to donors ([CHANGELOG](CHANGELOG.md)).

- **Source:** the [Office of Campaign and Political Finance](https://www.ocpf.us) (OCPF), from the
  files and API it publishes. Its report files start in 2002. `source` is `ocpf`.
- **Committees and candidates:** OCPF gives a candidate and their committee one number, so both have
  one id, and a candidate with no committee has a `committee` row in their own name. A candidate's
  office and district are those of their latest report in the cycle. `treasurer`, the address and
  `party` are as OCPF has them on the day of the build, since its reports do not carry them.
- **Offices:** `H` House, `S` Senate, `statewide` (its `district` tells governor `1109`, lieutenant
  governor `1110`, attorney general `1111`, secretary of state `1112`, treasurer `1113` and auditor
  `1114` apart), `governors_council`, `district_attorney`, `sheriff`, `clerk_of_courts`,
  `supreme_judicial_court_clerk`, `superior_court_civil_clerk`, `superior_court_criminal_clerk`,
  `register_of_deeds`, `register_of_probate`, `county_commissioner`, `county_treasurer`,
  `assembly_of_delegates` (Barnstable County's), `mayor` and `city_council`. `district` is OCPF's
  [code](https://api.ocpf.us/districts); a candidate whose account still names a district of an
  earlier map keeps that map's code, which the list no longer has.
- **Races:** the statewide offices every fourth year (2022, 2026); the Governor's Council, Senate and
  House every cycle; each special election OCPF lists; and any other office only where OCPF marks a
  candidate as on the ballot for it in either year of the cycle, so an open account makes no race. A
  city's council seats are one race. A candidate who ran in a special and in the regular election for
  the same seat is in the regular race, so a special can have no candidates. `candidate.on_ballot` is null in a race where OCPF marks
  nobody, as in every race for the House or Senate.
- **Receipts:** each gift is counted from one report. Late contribution reports, bank reports and
  the items that itemize another item repeat money and are left out. So are a lump of many givers'
  small gifts, which names nobody, and what a candidate paid out of pocket as a loan (`331`).
  `transaction_type` is OCPF's record type:

  | Table | Record types |
  |---|---|
  | `contribution` | `201` a person's gift, `401` in kind, `305` a card gift refunded (negative), `206` a candidate's loan, `332` a candidate's out-of-pocket gift |
  | `committee_transfer` | `202` a committee's gift, `402` in kind, `209` a transfer between independent expenditure PACs |
  | `organization_receipt` | `203` a union's or association's gift, `403` in kind, `211` a corporation's, `405` in kind |

  A `202`, `402` or `209` that gives no committee number is the one committee of the cycle with its
  name, else an `organization_receipt`: unions and PACs that file elsewhere are often filed so. A
  `305` that gives no first name is read the same way. `206` and `332` are self-funding, and so is a
  gift in the candidate's own name. A `332`'s `memo_text` names whom the candidate paid. A loan is
  counted as filed: some ballot measure committees report a corporation's loan as a `211`, and its
  repayment is spending, so does not net out here.
- **Spending:** `operating_expenditure` has each payment once. A committee that reports through its bank
  has the bank's list of debits (`311`), its loans repaid and gifts to committees among them. Any other
  has its periodic reports' payments (`301`–`304`, `307`, `308`, `310`, `314`, `316`, `317`, `319`,
  `320`). Items that itemize another, such as a card bill's charges, are left out, so
  `parent_source_record_id` is always null. `counted` is false for a committee's own money moved into savings
  or to a new account, and for a committee's independent expenditure, which no table holds yet. The
  rows of a committee that reports through its bank, counted or not, add up to the spending its
  reports give; the counted ones alone can be less. An independent expenditure PAC's own expenditures
  (`315`) are in no table yet, so its rows are its other payments alone. `payee_key` is null where the bank's line names nobody. Payees are grouped with
  the federal ones, by the same key. `payee_is_person` is a guess from the name on most rows.
- **Reported totals:** `reported_total` adds up a committee's own reports over the cycle, chosen
  so that no two cover the same money. `source_file` says which: `year_end`, a year-end or closing report; `bank`, the
  bank's monthly reports, for the months no year-end report covers; `periodic`, the reports of
  committees that have neither. While a year is open its figures run to `period_end`, the last bank
  report. `cash_on_hand_start` is worked back from the closing balance. `debts_owed_by` is null
  when the latest report is a bank's, which lists no debts. An independent expenditure PAC has no
  debts or closing cash until its year-end report, and a segregated fund has receipts alone.
  `candidate_loans` are the candidate's, those made outside the account included. A committee that
  opened a new account can have the old one's balance in its receipts again. The other columns are null: OCPF's reports do not split receipts by giver.
  Receipts include interest, refunds and transfers from savings and leave out gifts in kind, so they
  do not equal the gifts added up. A committee whose only reports are of deposits or of activity
  outside its account has no row.
- **Ballot measures:** those OCPF lists, with the committees it lists on each side. A question put to
  one town or region is left out. Each committee's receipts for a year are checked, to the cent,
  against the figure OCPF's website gives, wherever both are as of the same report.
  `ballot_measure_spending` is from the reports OCPF takes from spenders that are not registered
  committees. A report's unpaid bills are left out.
- **Columns:** `report_type` is OCPF's report type (`60` a deposit report), `file_num` its report's
  id and `amendment_indicator` `A` or `N`. `entity_type`, `fec_line`, `image_num` and
  `conduit_committee_id` are null: OCPF has none.
- **Terms:** CC BY 4.0 covers fundlens's work, as for the rest of the dataset. A keyword search of
  M.G.L. c. 55 §§1–37 found no limit on the use of contributor information. That is not a legal
  opinion.
- **Notice:** Massachusetts rows name people too. The
  [FEC notice below](#notice-contributor-information-and-the-fec) is federal law about FEC
  reports, not Massachusetts law: before soliciting anyone, or using these rows commercially,
  check Massachusetts law yourself.

## License and attribution

The dataset is licensed under the [Creative Commons Attribution 4.0 International
license](LICENSE) (CC BY 4.0). Credit it as:

> fundlens (fundlens.org), CC BY 4.0

The code that builds it is MIT-licensed. The FEC's own filings are public records.

## Notice: contributor information and the FEC

Federal law restricts how the contributor information in FEC reports may be used, and this
dataset's federal rows are drawn from those reports. 52 U.S.C. §30111(a)(4) and the FEC's rule at 11 CFR 104.15
say that information copied from them may not be sold or used by anyone to solicit contributions
or for any commercial purpose, other than using a political committee's name and address to
solicit contributions from that committee. Committees may include a few fictitious contributor
names in their reports to detect such use.

**These restrictions apply to that contributor information in this dataset (names, addresses,
employers and occupations, resolved into donors or not) independently of this license.** CC BY
4.0 grants what rights fundlens holds in the dataset; it cannot waive the law's limits on what
the information may be used for. Some states restrict the use of their own campaign-finance data
further.

This notice is not legal advice. If your use is commercial or involves contacting donors, read
11 CFR 104.15 and the FEC's guidance on it, and ask a lawyer.
