# fundlens: every FEC dollar — project spec

Linear initiative: fundlens (I-16). Project: P-NEU-107. Team: NEU. Glossary: `CONTEXT.md` at the repo root. Decisions and their rationale: `docs/adr/`. Original brief: `docs/campaign-finance-handover.md` (its Phase B).
This spec is the shared reference for every ticket in the project, read with the v1 spec (`fundlens-v1-federal-races-resolved-donors-public-dataset-project-spec.md`, "v1 §n" below). v1's §3 (architecture), §5 (pipeline) and §10–§12 (infrastructure, local development, testing) govern this project unchanged. This document adds to v1's §4 (silver), §7 (gold and API) and §9 (public dataset), and says where. A ticket needs its own `/planit` spec only where this document is silent.

## 1. Purpose

v1 tracks itemized money *into* committees: individuals' contributions, committee-to-committee money, independent expenditures from `pas2`, and organization receipts. This project adds the rest of what FEC publishes in bulk, so that fundlens accounts for every dollar FEC can show: what each committee reports it raised, spent, holds and owes; where its money went; every kind of outside spending on a race; and the leadership PACs and lobbyist bundlers around a candidate. It is the handover's Phase B ("whatever else is needed for complete federal coverage").

**Non-goals**, each with its reason:

- FEC's Postgres dump files: they duplicate the bulk files.
- The Form 1 and Form 2 filer lists and the false and fictitious filings list: they hold no money.
- The unofficial Senate electronic filings, 2008–2018: their money is already in `indiv`.
- The national parties' nonfederal accounts before 2002 ("soft money"): not among FEC's bulk files.
- Election results, Lobbying Disclosure Act data, state data.
- The Presidential map exports (`<yyyy>_overall_summary.csv`, `Contributions_by_Size.csv`, `Contributions_by_3Zip.csv`): FEC's own summaries of presidential candidates' reported figures and of their contributions by size and by place: aggregates of what the files fundlens reads already hold, in `contribution` and, from M1, the summary files. NEU-2141 may cite `Contributions_by_Size.csv` as a check on its gift-size buckets; it is never a source.
- `webl` and `candidate_summary`: they repeat figures the files fundlens reads already hold (§3's not-read table).

Raw filings, the `.fec` reports themselves, are a source from M5 (§9, ADR-0018): electronic filings from FEC's daily archive, and paper filings since 2019 by file number. FEC's paper archive is not read (§3.2).

## 2. Decisions

The first four were locked on 2026-11-02, the last two on 2026-11-18. v1 §2 stands for everything else.

| Area | Decision | Reason |
|---|---|---|
| Project boundary | A separate project from v1. M3.5 Organization money stayed in v1. | v1 ships on its own scope and Done line; M3.5 fixed a v1 bug ahead of v1's backfill. Rejected: amending the v1 spec, which would blur what v1 ships. |
| Lobbyist files | FEC's lobbyist bundling and lobbyist/registrant PAC files are in scope. | v1's "lobbying data" non-goal means Lobbying Disclosure Act data, not FEC disclosures. |
| Payees and organizations | Grouped by normalized name, never resolved with Splink, no industry coding. | ADR-0011: the hard cases are corporate structure, not spelling, and industry coding is a project of its own. Payees: ADR-0012. |
| Public dataset | Every silver table this project adds joins the dataset snapshot (§8). | The resolved dataset is the product (v1 §1). |
| Files read | The file catalogue (§3) is the only list of what fundlens reads. Every file on FEC's bulk-data page is in it or in §3's not-read table with a reason. | So "every FEC dollar" can be checked against FEC's own page. |
| Older builds | A live build transformed before one of this project's tables existed may lack it: gold and the snapshot read that cycle as having no rows of the table. A silver model always writes its partition, empty for a cycle before its source's first cycle. The tables are the backfill-pending tables (`CONTEXT.md`), listed in `BACKFILL_PENDING` in `fundlens/paths.py` (NEU-2352); a silver ticket adds its table there. When no build of a load has one, its `silver.<table>` view is empty, typed from the table's committed dataset schema (`docs/dataset/schema/<table>.json`). NEU-2180's backfill rebuilt every cycle and emptied the list on 2026-11-29 (PR #274): a build lacking a table not on the list fails the load and the snapshot again. M5's four tables (`raw_filing`, `loan`, `debt`, `bundler`) are on it: NEU-3158 and NEU-3312 rebuilt 2008–2026 only, and the live builds of 1980–2006 lack all four (checked 2026-12-23), so they stay until those cycles are rebuilt. | `load` rebuilds gold from every cycle's live build and the snapshot copies every one, and both refuse a build that lacks a table they read (v1 §3.4, §9), so without this the first new gold input breaks the weekly run. Rejected: writing a table into a published build in place, which changes a published build as nothing does today; a full backfill per milestone, which is four backfills. |

## 3. File catalogue

Bulk files are catalogued only in `fundlens.fec.files`: a file outside the file catalogue is neither downloaded nor read. v1 put six files in it (`cm`, `cn`, `ccl`, `indiv`, `pas2`, `oth`; v1 §4), which this project reads as v1 does. It adds the ten below.

- **Formats.** `zip`: a pipe-delimited text file with no header row, zipped, its columns named by a vendored header. `csv`: comma-delimited with a header row, not zipped. A CSV's header row must equal the entry's `columns` exactly, the same names in the same order; extract refuses a download that differs, and transform checks the bronze file again before reading it. FEC serves its CSVs in one dialect: the header row unquoted, every data field double-quoted (a blank one as `""`, read as NULL), LF line endings, no BOM. Bronze keeps either format as downloaded (ADR-0002); transform rewrites both as UTF-8 without NUL bytes under `scratch/` before reading them. NEU-2138 adds the `format` field and the CSV reader.
- **URL shapes**, each below `FEC_BULK_URL` (`https://www.fec.gov/files/bulk-downloads`), given by the entry's `url_pattern` (`{yyyy}` and `{yy}` its only placeholders; a zip without one is at `{yyyy}/<name>{yy}.zip`). Three:
  1. Per cycle, in the cycle's directory: `<yyyy>/<name><yy>.zip` and `<yyyy>/<name>_<yyyy>.csv`.
  2. Per cycle, in an undated directory: `data.fec.gov/leadership<yyyy>.csv`.
  3. One undated file for every cycle: `data.fec.gov/lobbyist.csv`.
- **FEC rewrites some historical CSVs daily.** `committee_summary_2008.csv` carried that day's `Last-Modified` on 2026-11-18; `leadership2010.csv` carried 2 January 2025. The change check is `Last-Modified` and size, as for zips, so re-extracting a historical cycle downloads those CSVs again and writes a new dated bronze object. The weekly run extracts only the current cycle.
- **First cycles are the page's.** Both tables below record FEC's bulk-data page, <https://www.fec.gov/data/browse-data/?tab=bulk-data>, as read on **2026-11-18**: the files it links, the URL each link has, and the earliest two-year range it links for each. FEC labels a file by its range (`2009–2010`); the first cycle is the range's even year. No file's contents were read for this section.

### 3.1 Read by this project

| File | On FEC's page as | Format | URL pattern | First cycle | Milestone | Catalogued by |
|---|---|---|---|---|---|---|
| `weball` | Candidate summary | zip | `<yyyy>/weball<yy>.zip` | 1980 | M1 | NEU-2142 |
| `webk` | PAC summary | zip | `<yyyy>/webk<yy>.zip` | 1996 | M1 | NEU-2142 |
| `committee_summary` | Committee summary | csv | `<yyyy>/committee_summary_<yyyy>.csv` | 2008 | M1 | NEU-2142 |
| `oppexp` | Operating expenditures | zip | `<yyyy>/oppexp<yy>.zip` | 2004 | M2 | NEU-2151 |
| `ie_24_48` | Independent expenditures (24- and 48-Hour Reports) | csv | `<yyyy>/independent_expenditure_<yyyy>.csv` | 2010 | M3 | NEU-2164 |
| `ElectioneeringComm` | Electioneering communications | csv | `<yyyy>/ElectioneeringComm_<yyyy>.csv` | 2010 | M3 | NEU-2164 |
| `CommunicationCosts` | Communication costs | csv | `<yyyy>/CommunicationCosts_<yyyy>.csv` | 2010 | M3 | NEU-2164 |
| `leadership` | Leadership PACs and sponsors | csv | `data.fec.gov/leadership<yyyy>.csv` | 2010 | M4 | NEU-2174 |
| `lobbyist` | Lobbyist/registrant committees | csv | `data.fec.gov/lobbyist.csv` | undated: one file, labelled 2007–2026 | M4 | NEU-2174 |
| `lobbyist_bundle` | Lobbyist bundled filings | csv | `data.fec.gov/lobbyist_bundle.csv` | undated: one file, labelled 2009–2026 | M4 | NEU-2174 |
| `electronic` (a day archive) | Electronically filed reports (.fec) | one zip per day | bucket key `bulk-downloads/electronic/<yyyymmdd>.zip` | 2000-10-15, kept from 2023-01-01 | M5 | NEU-3152 |

- The page links every file above for each cycle from its first to 2026, with no gap.
- `weball` and `webk` have no header file on FEC's site: the page links one for `oppexp` and for each of v1's six, and `data_dictionaries/<file>_header_file.csv` was a 404 for both on 2026-11-05 (`docs/measurements/summary-files-2024.md`, its header-sources row). Their column lists are vendored from FEC's file descriptions (NEU-2142).
- Every `oppexp` line, in every cycle, ends with a `|` after its last column, so it splits into 26 fields, the last empty: the entry is catalogued with `trailing_delimiter`, and `register_bulk` reads such a line under its 25 columns unchanged. The zip's one member is `oppexp.txt` in every cycle, and its dates are `MM/DD/YYYY`. Every cycle 2004 to 2026 was read through `register_bulk` on 2026-11-21 with no cast failing (`docs/specs/NEU-2151-oppexp-catalogue-extract-fixture.md` §5).
- The 24/48-hour file is catalogued as `ie_24_48`, not under FEC's name: a file's DuckDB view is named for its entry, and silver's `independent_expenditure` table would be refused beside a view of that name in every cycle's transform (DuckDB 2.0.0, tried 2026-11-24). Its `url_pattern` still writes FEC's name. `ie_24_48` is its view, its bronze folder, its `--file`, its `gold.meta.source_dates` key and its rows' `source_file` (`docs/specs/NEU-2164-outside-spending-csvs-catalogue-fixture.md` §1.1).
- Every cycle of the three outside-spending files, 2010 to 2026, was read through `register_bulk` on 2026-11-24 with no cast failing (`docs/specs/NEU-2164-outside-spending-csvs-catalogue-fixture.md` §5). The 24/48-hour file's header row is lower case. Dates are `DD-MON-YY` in `ie_24_48` and `ElectioneeringComm`, `YYYYMMDD` in `CommunicationCosts`. `CommunicationCosts` carries the itemized files' transaction key, so its view reads a repeated row once.
- `ElectioneeringComm` starts in 2010, not 2008 as the Linear tickets said until this spec was written: the page links nine files, 2010 to 2026, and `2008/ElectioneeringComm_2008.csv` was a 404 on 2026-11-18.
- `leadership` exists for even years only, 2010–2026: `leadership2008.csv` and every odd year tried (2009, 2011, 2023, 2025) answered 404 on 2026-11-25. Each file holds one row per leadership PAC of its cycle. The two undated files hold every cycle from 2010: `lobbyist.csv` Form 1s filed from 2009-03-10, `lobbyist_bundle.csv` reports whose coverage ends from 2009-04-30, each placed in a cycle by its own date. All three are read through `register_bulk` with no cast failing (`docs/measurements/leadership-lobbyist-2024.md` Q1, Q12; §7.1).
- **The electronic-filing archive is a day archive, not a bulk file** (NEU-3152; §9, ADR-0018). `fundlens.fec.files.ARCHIVES` catalogues it beside `CATALOGUE`: one zip per day under `bulk-downloads/electronic/` in FEC's public bucket (`FEC_ARCHIVE_URL`), found by listing the bucket anonymously (`list-type=2`) with each key's size and `Last-Modified`, and downloaded from the bucket by key, since `www.fec.gov`'s redirect answered 0-byte bodies for 915 day zips under load (`docs/spikes/raw-electronic-filings.md` Q1). A day is the zip's own name: `20240101`, `20240101_2` (three days have a second zip) or a range zip (`19970620-20010201`, `20010201-20010403`), all days like any other. Bronze keeps each as downloaded, `bronze/electronic/<day>/<download date>.zip`, with the listed size and `Last-Modified` as object metadata. A day whose newest object's size or `Last-Modified` differs from the listing is downloaded again as a new dated object, since FEC adds filings to past days (Q1j); one that matches is not fetched. The selector is a range of days, a range zip dated by its first: `fundlens extract-archive --since --until`, by default 2023-01-01 to today, which the weekly run's extract step runs first. Its zips never stay on the box (ADR-0002), and it writes no marker: the `extracted` marker is the bulk files'. NEU-3153 reads them in transform: `fundlens.fec.raw_filings` parses each day once into `parsed/electronic/<day>/<download date>/` in R2 (beside silver, never on the box's scratch), and silver `raw_filing` marks the filing that counts per chain.

### 3.2 On FEC's page and not read

| File | On FEC's page as | Linked for | Why not |
|---|---|---|---|
| `webl` | House/Senate current campaigns | 1996– | `weball`'s rows, identical on every measure in 2024 and in 2004 (`docs/measurements/summary-files-2024.md` Q1, Q3, Q8; Decision 6) |
| `candidate_summary` | All candidates | 2008– | The sum of `committee_summary`'s own rows for a candidate's principal and authorized committees; candidate figures are summed from the committees fundlens credits to the candidate instead (the same measurement, Decisions 1 and 6) |
| `<yyyy>_overall_summary.csv`, `Contributions_by_Size.csv`, `Contributions_by_3Zip.csv` under `Presidential_Map/<yyyy>/` | Presidential candidate map exports | 2008, 2012, 2016, 2020, 2024 | FEC's aggregates of what the read files already hold (§1) |
| `Form2Filer` | New statements of candidacy (Form 2) | 2008– | No money |
| `Form1Filer` | New statements of organization (Form 1) | 2010– | No money |
| `FalseFictitiousFilings.csv` | False and fictitious filings | one file, labelled 2016–2026 | No money |
| Postgres dump files | Postgres database dump files | one listing, "1975 to present" | Schedules A, B and E and committee history again: they duplicate the bulk files |
| Senate filings at `docquery.fec.gov/senate/` | Senate unofficial electronic filings | 2008–2018 | Already in `indiv` |
| Daily `.fec` archives under `paper/` | Paper filed reports (.fec) | by day | Over 99% of its Schedule A money is 2006–2018's, 64% of it Senate campaigns' receipts, which FEC keys into the bulk files; it holds almost nothing since 2019. The paper filings fundlens lacks are fetched by file number instead (NEU-3157; §9, ADR-0018) |

The page has 26 download entries, each under its own label: v1's six, §3.1's ten bulk files and the day archive of the electronic filings, and the nine rows above. A file FEC adds to the page later goes in one of the two tables, by the ticket that notices it.

## 4. Reported totals (M1)

FEC's own summary figures for every candidate and committee: total receipts and disbursements, cash on hand, debts, loans and unitemized (under $200) money, beside fundlens's itemized totals, with a coverage figure and a reconciliation check.

**Shared contracts** (the milestone's first, on the file catalogue and CSV files, is §3):

- Reported totals are FEC's figures, kept as filed, never summed with itemized money: a page shows "reported" and "itemized by fundlens" side by side, and `coverage = itemized / reported`.
- Source precedence per cycle, as NEU-2140 measured it (`docs/measurements/summary-files-2024.md`, Decisions 1, 2 and 6, which hold the figures). 2008–: committee figures are `committee_summary`'s, one row per committee, with `webk` only for a measure it leaves blank (Form 5 and Form 7 filers); candidate figures are the sum of the committees fundlens credits to the candidate. 1996–2006: `webk` for committees, `weball` for candidates. 1980–1994: `weball` only, with no committee-grain file. `webl` and `candidate_summary` are not read (§3.2).
- Unitemized individual money is a committee-level lump, never attributed to a donor.

The rules below were written by NEU-2141 (`docs/specs/NEU-2141-reported-totals-spec-section.md`, which holds each decision's rejected alternatives and Appendix A, the checks made for it). "Q" and "Decision" numbers are NEU-2140's measurement's (`docs/measurements/summary-files-2024.md`). A rule that rests on no measurement says "asserted, not measured" and names the ticket that checks it.

### 4.1 Silver `reported_total`

Key `(cycle, committee_id)`. Columns, in order: `cycle, source, jurisdiction, source_file, committee_id, period_start, period_end`, then the 23 measures below. `source` is `fec` and `jurisdiction` `US`, as every silver table's (v1 §4).

Each measure is the file's figure as filed, `DECIMAL(14,2)`: a blank is NULL, a filed 0 is 0, and nothing is netted, corrected or derived from another measure except where the table says so. `INDV_CONTB = INDV_ITEM_CONTB + INDV_UNITEM_CONTB` fails for 166 committees in 2024, filers' arithmetic mostly (Q4c), so all three are stored as filed and no check enforces the identity. A reporting period is stored as filed too, even reversed: C00807263 files `CVG_START_DT` 20241004 and `CVG_END_DT` 20240131 in `committee_summary_2024.csv` (read 2026-11-19), so no check orders `period_start` against `period_end` (NEU-2395). Dates are `DATE`: `committee_summary` writes `YYYYMMDD`, the zips `MM/DD/YYYY`. `period_start` and `period_end` are the committee's **reporting period** (`CONTEXT.md`).

| Column | `committee_summary` (2008–) | `webk` (1996–2006; a blank measure's fill from 2008) | `weball` (`candidate_reported_total`, §4.2) |
|---|---|---|---|
| `period_start` | `CVG_START_DT` | — | — |
| `period_end` | `CVG_END_DT` | `CVG_END_DT` | `CVG_END_DT` |
| `receipts` | `TTL_RECEIPTS` | `TTL_RECEIPTS` | `TTL_RECEIPTS` |
| `disbursements` | `TTL_DISB` | `TTL_DISB` | `TTL_DISB` |
| `cash_on_hand_start` | `COH_BOP` | `COH_BOP` | `COH_BOP` |
| `cash_on_hand_end` | `COH_COP` | `COH_COP` | `COH_COP` |
| `debts_owed_by` | `DEBTS_OWED_BY_CMTE` | `DEBTS_OWED_BY` | `DEBTS_OWED_BY` |
| `debts_owed_to` | `DEBTS_OWED_TO_CMTE` | — | — |
| `individual_itemized` | `INDV_ITEM_CONTB` | — | — |
| `individual_unitemized` | `INDV_UNITEM_CONTB` | — | — |
| `individual_total` | `INDV_CONTB` | `INDV_CONTRIB` | `TTL_INDIV_CONTRIB` |
| `individual_refunds` | `INDV_REF` | `INDV_REFUNDS` | `INDIV_REFUNDS` |
| `party_contributions` | `PTY_CMTE_CONTB` | — | `POL_PTY_CONTRIB` |
| `other_committee_contributions` | `OTH_CMTE_CONTB` | `OTHER_POL_CMTE_CONTRIB` | `OTHER_POL_CMTE_CONTRIB` |
| `candidate_contributions` | `CAND_CNTB` | `CAND_CONTRIB` | `CAND_CONTRIB` |
| `candidate_loans` | `CAND_LOAN` | `CAND_LOANS` | `CAND_LOANS` |
| `other_loans` | `OTH_LOANS`; where that is blank, `TTL_LOANS` less `CAND_LOAN` (a blank as 0) | `TTL_LOANS_RECEIVED` less `CAND_LOANS` | `OTHER_LOANS` |
| `candidate_loan_repayments` | `CAND_LOAN_REPYMNT` | `CAND_LOAN_REPAY` | `CAND_LOAN_REPAY` |
| `other_loan_repayments` | `OTH_LOAN_REPYMTS` | `LOAN_REPAY` | `OTHER_LOAN_REPAY` |
| `transfers_in` | `TRANF_FROM_OTHER_AUTH_CMTE` | `TRANS_FROM_AFF` | `TRANS_FROM_AUTH` |
| `transfers_out` | `TRANF_TO_OTHER_AUTH_CMTE` | `TRANF_TO_AFF` | `TRANS_TO_AUTH` |
| `independent_expenditures` | `INDT_EXP` | `IND_EXP` | — |
| `party_coordinated` | `COORD_EXP_BY_PTY_CMTE` | `PTY_COORD_EXP` | — |
| `operating_expenditures` | `OP_EXP + TTL_OP_EXP` (a blank as 0; NULL when both are blank) | — | — |
| `federal_funds` | `FED_FUNDS` | — | — |

- **What the mapping rests on.** `individual_total` holds itemized plus unitemized money in all three files (Decision 3; Q4). `committee_summary` and `webk` agree within $1 on receipts for 9,843 of 9,845 shared committees, and on debts, other committees' contributions, transfers in and refunds for every one (Q2a). The column names are `committee_summary_2024.csv`'s own header row, read 2026-11-18, and the zips' are FEC's file descriptions (the measurement's header-sources row). The loan, repayment and operating-expenditure rows rest on NEU-2141's Appendix A: `TTL_LOANS = CAND_LOAN + OTH_LOANS` at 911 of 912 candidate committees with loans, while other committees, whose Form 3X has one loans line, leave `OTH_LOANS` blank (103 of 109); `TTL_LOAN_REPYMTS` is the two repayment figures added at 586 of 588, and is not stored; Form 3 and 3P filers fill `OP_EXP` and Form 3X filers `TTL_OP_EXP`, and 78 committees fill both with different figures in 2024, the largest campaigns turned PACs, each column holding a different form's reports (the two together inside `TTL_DISB` at every one). **Asserted, not measured:** that `webk`'s `LOAN_REPAY` leaves out candidate loan repayments, and its `IND_EXP` and `PTY_COORD_EXP` against `committee_summary`'s; NEU-2143 compares each on 2024's shared committees and amends this table if one differs.
- **Rows, 2008 on.** One row per `CMTE_ID` of `committee_summary` that is a committee of the cycle in silver `committee`. The file repeats a committee once per linked candidate (65 committees, 136 rows in 2024, Q1), and now and then lists a committee twice over different periods: `C00830356` in 2026, once from 2025-01-01 and once from 2026-07-15, both to 2026-10-15 (NEU-2454). The transform keeps the row covering the cycle to date, the earliest `CVG_START_DT` and then the latest `CVG_END_DT`, and fails if the committee's rows over that period differ in anything but `CAND_ID` and `Link_Image`. Each measure is `committee_summary`'s, except that a Form 5 filer (type I) or Form 7 filer (type C) takes each measure its row leaves blank from `webk`, where `webk` holds the committee: a Form 5 filer's `committee_summary` row carries only `INDT_EXP`, and a Form 7 filer's only a communication-cost figure this table does not hold (204 and 68 committees in 2024, Q2f2; NEU-2141 Appendix A). No other committee's blank is filled (NEU-2143): a Form 3X committee's blank candidate-contribution and candidate-loan lines are lines its form lacks, which `webk` gives as 0, and filling them would make nearly every PAC's row `committee_summary+webk`. `source_file` is `committee_summary+webk` when any measure came from `webk`, else `committee_summary`. A committee only in `webk` gets no row: the 2,248 committees only in `webk24` carry no money but one bad Form 5 record (Q1). 2024: 13,995 committees, 13,994 of them silver committees (Q1i).
- **Rows, 1996–2006.** One row per `webk` committee in silver `committee`, `source_file` `webk`. House and Senate campaign committees have none: `webk04` holds 54 candidate committees (Q8).
- **Rows, 1980–1994.** None. The model still writes its partition, empty (§2, older builds).
- A row whose every measure is blank is kept: FEC lists the committee and reports nothing.
- **Not held:** FEC's `FED_CAND_CMTE_CONTB` (Form 3X line 23), which reconciles with neither the gross nor the net 24Ks (Decision 8), `OTHER_RECEIPTS`, and Form 7's `TTL_COMMUNICATION_COST`, which M3 does not hold either (§6.2). Adding a measure later is an additive dataset change.

### 4.2 Silver `candidate_reported_total`

Key `(cycle, candidate_id)`. Columns as `reported_total`'s with `candidate_id` in place of `committee_id`. Written from `weball`, the mapping's last column, for 1980–2006: one row per `CAND_ID` that is a candidate of the cycle in silver `candidate`, `source_file` `weball`. A measure `weball` lacks is NULL: `period_start`, `debts_owed_to`, the itemized and unitemized split, `independent_expenditures`, `party_coordinated`, `operating_expenditures`, `federal_funds`. From 2008 the partition is empty: candidate figures are summed from `reported_total` (§4.3), so the dataset never holds a 2008+ candidate figure the site contradicts.

`weball`'s rows are not additive across candidates: it lists a committee's money under each candidate id linked to it (248 rows in 2024, $789.4M, Q3h3). Before 2008 that stands as filed. A candidate alias has no gold row (v1 §7.1), so its repeat is in no race; a person's ids for two different races each keep their row.

`webl` and `candidate_summary` are not read (§3.2).

### 4.3 Candidate figures

- **2008 on: the sum of the candidate's credited committees' `reported_total` rows** (Decision 1). The credited committees are those `04_contribution.sql`'s `linked` rule gives the candidate (v1 §4): linked P or A, or the committee `candidate.principal_committee_id` names; a committee linked to two candidates is the principal link's, then one standing in a race of the cycle, then that of the candidate its `cm` row names, then the lower `candidate_id`'s (v1 §4, NEU-2589); a candidate alias is credited none. Each committee has one candidate, so the figures add up across candidates as FEC's candidate files do not. Against `candidate_summary.Total_Receipt` the sum is within 1% for 2,235 of 2,255 candidates (99.11%; 99.95% of those with receipts), every mismatch explained (Q3g, Q3h).
- A measure is the sum over the credited committees that have it, NULL when none does. `reported_period_start` is the earliest, `reported_period_end` the latest.
- **Transfers between a candidate's own committees are not netted out**: each is in one committee's disbursements and another's receipts. FEC does not net them either: `weball` equals the committees' sum exactly for all 2,118 House and Senate candidates with a credited committee (Q2g, Q2h).
- **A handoff's committee is the second candidate's alone** (`fec/handoffs.csv`'s `to_candidate_id`), whole, in the cycle of the handoff: a cycle-to-date row cannot be split at `handoff_date`. In 2024 `C00703975`'s $1,175,189,365 of receipts is Harris's, and Biden has no credited committee, so his reported fields, `itemized_total` and `coverage` are NULL beside $73,961,689 of itemized individual money (Q3k, Q3n). FEC's files list the row under both. Rejected: both candidates (the race counts $1.175B twice), neither (the largest campaign of 2024 shows no cash on hand), and apportioning by itemized share (fundlens's estimate, not FEC's figure).
- **A campaign turned PAC counts whole.** A committee credited through `principal_committee_id` alone, which `ccl` no longer designates P or A, adds its whole cycle-to-date row, what it raised after converting included: ten candidates in 2024, $523.3M, $495.9M of it Trump's NEVER SURRENDER (`C00828541`) and $23.2M Kunce's Heartland Patriots (Q3h). Itemized money follows the same rule with no date cut, so coverage compares like with like. `candidate_cycle.reported_includes_converted_committee` is true for such a candidate, so a page can say why its figure differs from FEC's, which credits these committees to no one.
- **Before 2008:** the candidate's `candidate_reported_total` row as filed. The flag is false.

### 4.4 Gold fields

The `reported_*` fields and `coverage` are NULL where there is no reported row, or the cycle's file lacks the measure, never 0. `itemized_total` is fundlens's own figure, and has its own rule below.

| Table | Added |
|---|---|
| `committee_cycle` | `reported_<measure>` for each of the 23 measures; `reported_period_start`, `reported_period_end`, `reported_source_file`; `itemized_total`; `coverage` |
| `candidate_cycle` | The same, by §4.3, and `reported_includes_converted_committee`. `reported_source_file` is `committee_summary` from 2008 and `weball` before |
| `race_candidate` | `reported_receipts`, `reported_disbursements`, `reported_cash_on_hand_end`, `reported_debts_owed_by`, `coverage`: the candidate's `candidate_cycle` values |
| `race` | `reported_cash_on_hand`: the sum of its candidates' `reported_cash_on_hand_end`, NULL when none has one |

- **`itemized_total`** (`CONTEXT.md`). A committee's is `total_individual + total_from_organizations − total_refunds` (v1 §7.1; NEU-2265), never NULL: individuals' and organizations' money on line 11(a)(i), gross of refunds, which is what `INDV_ITEM_CONTB` counts. A candidate's is the sum of its credited committees' (§4.3), NULL when it has none. It is a comparison figure: it is in no race total and no top list, and `total_individual` is unchanged. It is the one candidate figure that includes organization money; it reads `committee_cycle`, not `organization_receipt`, so ADR-0011's "only gold readers" stands.
- **`coverage`** (`CONTEXT.md`) = `itemized_total ÷ reported_individual_itemized`, a ratio (0.9412), not a percentage, stored as computed.
  - The numerator is individual plus organization money (Decision 4): within 1% of FEC's itemized figure at 5,114 committees against 4,440 for individual money alone, and at super PACs 802 against 386 (Q5g). Those counts were taken net of refunds; the numerator is gross because `INDV_ITEM_CONTB` is (NEU-2265: VIVEK 2024 reads −2.06% net, −0.17% gross). On the gross basis, on 2024's first published build with reported totals (`20261119T212247Z`): within 1% at 6,525 of 8,721 committees with a coverage, and at super PACs 893 of 1,035; 131 over 1% (`docs/runbooks/reported-totals-run.md`, Log 2026-11-20).
  - NULL when `reported_individual_itemized` is NULL or 0; so NULL before 2008, whose files have no itemized figure (Q8), and for Form 4 and Form 5 filers.
  - NULL at a conduit (`committee.is_conduit`): ActBlue's and WinRed's `INDV_ITEM_CONTB` ($3.76B and $1.61B in 2024) include the earmarks fundlens counts at the recipient (ADR-0004; Q5m).
  - It can exceed 1. Where a filer put counted money on a line the bulk file does not show, fundlens is over (71 committees, $10,791,881, after NEU-2276; Q6 after NEU-2276); where FEC adds a superseded filing to its amendment, FEC is over (NEU-2196). Shown as it is. Rejected: capping at 1 (presents unmatched money as matched), and NULL above 1.01 (a committee flips between a figure and nothing as filings are amended).
  - A candidate's is summed over its credited committees on both sides: their `itemized_total`s over their reported itemized figures, so Harris's spans the whole of `C00703975`. Candidate committees take ORG-typed gifts (812 within 1% of FEC with them, 728 without, Q5g).
- A hybrid PAC's `total_individual` and `total_from_organizations` hold its contribution account alone (v1 §7.1), which is what its `INDV_ITEM_CONTB` counts, so its coverage needs no special rule.

### 4.5 Reconciliation

Gold `reconciliation (committee_id, cycle, measure, fundlens, reported, ratio)`, key `(committee_id, cycle, measure)`: the committees where fundlens's figure exceeds FEC's reported one by more than 1%. Built by every load, published, and **never failing the build**: FEC's figures lag amendments, and a filer's line choice is not fundlens's to fix.

- M1 writes one measure, `individual_itemized`: `fundlens` is `itemized_total`, `reported` is `reported_individual_itemized`, `ratio` is `fundlens ÷ reported`. The `measure` column is there for later milestones.
- A committee is listed when `reported` is not NULL, it is not a conduit, and `fundlens − reported > 0.01 × reported`. A reported 0 beside fundlens money is listed with `ratio` NULL: a 0 is a figure FEC gives. A blank reported figure is not listed.
- No dollar floor, as the measurement's excess list had none. Over only: a shortfall is coverage below 1.
- 2008 on, since no earlier file has the measure.
- The measurement's list, on the net basis and before its bugs were fixed, was 725 committees and $1.94B (Q6); NEU-2192 to NEU-2199 and NEU-2276 took the diagnosed causes out, leaving 71 unexplained. On 2024's first published build with reported totals (`20261119T212247Z`, gross basis), the table holds 163 rows and $55,349,367 over, 23 of them a reported 0. Of its top ten, seven are a filer's line choice (lines 12, 13 and 15) and three are filed: NEU-2400, NEU-2401, NEU-2402 (`docs/runbooks/reported-totals-run.md`, Log 2026-11-20).

### 4.6 Gift sizes

Gold `candidate_gift_size (candidate_id, cycle, bucket, amount, donors)`, key `(candidate_id, cycle, bucket)`.

| `bucket` | Holds | `donors` |
|---|---|---|
| `unitemized` | The candidate's `reported_individual_unitemized`, as filed | NULL |
| `200_or_less` | Donors whose gift size is $200 or less, those netting $0 or less among them | their count |
| `under_500` | over $200 and under $500 | their count |
| `under_1000` | $500 and under $1,000 | their count |
| `under_2000` | $1,000 and under $2,000 | their count |
| `2000_or_more` | $2,000 or more | their count |

- **Gift size** (`CONTEXT.md`) is a donor's net gifts to one candidate in the cycle: the sum, per `donor_id`, of the rows `candidate_cycle.total_individual` counts for that candidate (v1 §4: not self-funding, not other-lines money, refunds netting). A donor's aggregate decides the bucket: 20 gifts of $50 are one `under_2000` donor. `amount` is the bucket's donors' gift sizes added up.
- The five itemized buckets add up to `candidate_cycle.total_individual`, and a gold check fails the build if they do not. A candidate with a counted contribution has all five rows, a bucket with no donor at 0.
- The `unitemized` row exists only where the candidate has a reported unitemized figure: 2008 on. It is FEC's lump as filed, beside the itemized buckets, never added to one (the milestone's contract). A handoff's first candidate has none.
- A cycle loaded before `resolve` has no `donor_id`s and so no itemized bucket rows, as its `contributor_count` is NULL (v1 §7.1).
- Organization money is in no bucket: an organization is not a donor.
- Rejected: buckets by single gift (20 gifts of $50 are one $1,000 donor, not twenty $50 ones); the aggregate per committee, as FEC's itemization threshold is taken (one person in two buckets for one candidate); folding itemized donors at $200 or less into the unitemized bucket, as FEC's presidential `Contributions_by_Size.csv` does (**asserted, not measured**; §1 allows it as a check, never a source).

### 4.7 What each cycle range has

| | 2008– | 1996–2006 | 1980–1994 |
|---|---|---|---|
| Committee reported totals | every measure; Form 5 and Form 7 filers' from `webk` | `webk`'s measures; none for House and Senate campaign committees | none |
| Candidate reported totals | credited committees' sum | `weball`'s measures | `weball`'s measures |
| Missing measures | — | `period_start`, `debts_owed_to`, itemized and unitemized, `operating_expenditures`, `federal_funds`; and `party_contributions` (committees), `independent_expenditures` and `party_coordinated` (candidates) | as 1996–2006 |
| `coverage`, `reconciliation` | yes | NULL, no rows | NULL, no rows |
| Gift sizes | six buckets | five itemized | five itemized |

A page shows a missing figure as "not reported", never 0 (NEU-2146).

### 4.8 Dataset and older builds

`reported_total` and `candidate_reported_total` join the public dataset (§8): NEU-2143 adds both to `DATASET_TABLES`, `columns.yaml`, the schemas, the changelog, the README and `paths.BACKFILL_PENDING` in the PR that builds them. Their README entry says a reported total is never to be added to `contribution` amounts.

## 5. Spending (M2)

Where committees' money goes: `oppexp` operating expenditures (2004–) as silver `operating_expenditure`, a rule-based spending category, spending totals on committee and race pages, an itemized spending list, and payee pages.

**Shared contracts:**

- A sub-itemized payment counts once, at its parent, in every cycle: the parent counts whatever its memo code, and a sub-item never does. Every other `MEMO_CD = 'X'` row is not counted.
- Refunds and offsets net out: amounts are summed as filed.
- Payees are grouped by `payee_key`, the rule that makes an organization key (`organization_key`, ADR-0011), never resolved with Splink. A payee page lists who paid it, by cycle. A person, or a name that names nobody, has no page (ADR-0012).
- `spending_category` is one of a fixed list of 15, from a measured purpose-text rule, else from FEC's `CATEGORY` where the code is one filers use reliably, else `other`.
- Spending is never a contribution and never in any receipt total.

The rules below were written by NEU-2150 (`docs/specs/NEU-2150-spending-spec-section.md`, which holds each decision's rejected alternatives). "Q" and "Decision" numbers are NEU-2149's measurement's (`docs/measurements/oppexp-2024.md`). A rule that rests on no measurement says "asserted, not measured" and names the ticket that checks it.

### 5.1 Silver `operating_expenditure`

`sql/silver/12_operating_expenditure.sql` (NEU-2152), from `oppexp`. Key `(cycle, source, source_record_id)`. `source` is `fec` and `jurisdiction` `US`, as every silver table's (v1 §4).

Columns, in order:

| Column | From | Notes |
|---|---|---|
| `cycle`, `source`, `source_record_id`, `jurisdiction` | `SUB_ID` | Unique in the file (Q1a) |
| `committee_id` | `CMTE_ID` | The committee that paid |
| `candidate_id` | — | Nullable. `04_contribution.sql`'s credit rule applied to `committee_id` and `date` (v1 §4; project spec §4.3): linked P or A, or the committee `candidate.principal_committee_id` names; a handoff's committee by the row's date; a candidate alias is credited none |
| `payee_name` | `NAME` | As reported |
| `payee_key` | — | `organization_key(NAME)`, evaluated once per distinct name. NULL only for a row with no name (91 counted rows, $34,042, Q9c) |
| `payee_city`, `payee_state`, `payee_zip` | `CITY`, `STATE`, `ZIP_CODE` | As reported |
| `payee_is_person` | — | §5.4 |
| `amount` | `TRANSACTION_AMT` | `DECIMAL(14,2)`, as filed, negative amounts included (§5.2). A blank is NULL: 2012's file has 123 such rows, 91 counted (NEU-2569) |
| `date` | `TRANSACTION_DT` | `DATE` from `MM/DD/YYYY`. A spender's impossible year is kept as filed (years 1201 to 9201 appear in every cycle, Q2) |
| `purpose` | `PURPOSE` | As reported |
| `fec_category` | `CATEGORY` | FEC's code as a three-character string: one written without its leading zeros (`1`, `01`) is the code it pads to. Any other value is kept as filed |
| `spending_category`, `category_source` | — | §5.3 (`transform.spending`, NEU-2153), evaluated once per distinct (`fec_category`, `PURPOSE`) pair |
| `election_code` | `TRANSACTION_PGI` | |
| `report_type`, `amendment_indicator` | `RPT_TP`, `AMNDT_IND` | |
| `memo_code`, `memo_text` | `MEMO_CD`, `MEMO_TEXT` | |
| `entity_type` | `ENTITY_TP` | As filed, blank as NULL |
| `tran_id`, `back_ref_tran_id` | `TRAN_ID`, `BACK_REF_TRAN_ID` | |
| `parent_source_record_id` | — | Nullable. The `source_record_id` of the row on the same committee and filing whose `TRAN_ID` is this row's `BACK_REF_TRAN_ID`, other than the row itself: a row naming its own `TRAN_ID` is no sub-item (4 rows in 2024, the measurement's setup). Set, the row is a sub-item (`CONTEXT.md`). Where a filing holds that `TRAN_ID` on two rows, the lower `SUB_ID` (none does in 2024 once repeated rows are read once, Q5d) |
| `image_num`, `file_num` | `IMAGE_NUM`, `FILE_NUM` | |
| `is_in_kind` | — | §5.4 |
| `counted` | — | §5.2 |

Not held: `RPT_YR`, `LINE_NUM`, `FORM_TP_CD`, `SCHED_TP_CD`, `CATEGORY_DESC`. The file holds three lines and nothing else, Form 3 line 17, Form 3P line 23 and Form 3X line 21(b), plus 47 rows on a line written `21` (Q1d). Adding a column later is an additive dataset change.

**Rows.** Every `oppexp` row whose committee is a committee of the cycle in silver `committee`, except:

- A **repeated row** (`CONTEXT.md`) is read once: `register_bulk` drops the copies, since `oppexp` has all four `TRANSACTION_KEY` columns. 2,943 rows, $3,238,816, on 11 filings in 2024; the raw filings hold each transaction once (Q5).
- A row on a **superseded filing** is dropped, as `contribution` drops it: `FILE_NUM` in `04_contribution.sql`'s `superseded_filing` set, the receipt side's, alone (Decision 2). 47 filings in 2024, 26 of them with `oppexp` rows, $15,117,610 of counted spending (Q6). The model must run where that set is in scope, or build it from the same three statements. A payment-side rule would add 23 filings and $124,469, of which 10 filings and $105,184 are a different report repeating payments, not an amendment; neither it nor its same-report variant (13 filings, $19,286) is adopted (Q6e, Q6e2).
- A row whose filer `cm` lacks is dropped, as `independent_expenditure`'s is: 3 filers, 18 rows, $121,715,789 in 2024, $121.2M of it one filer's four rows paid to itself (Q1h, Q9b).

No row is dropped as an overlap: no `oppexp` row shares a `SUB_ID`, or a filing, `TRAN_ID` and amount, with `pas2`, `oth` or `indiv`, and none is a silver `committee_transfer` or `independent_expenditure` row (Q7, Decision 3). There is no paper row to treat differently: no cycle has more than 4 rows without a `TRAN_ID` (Q4c).

Every sub-item and every memo row is kept, with `counted` false, so the itemized list can show a card bill's charges without counting them twice. Rejected: dropping them, and a second table for them.

**2024 on this contract.** The measurement counted 1,550,230 rows and $9,715,514,602 (R4, every filer). Of those, 5 rows and $121,230,310 are at filers `cm` lacks (Q8a, Q11e). So silver's 2024 partition should count **1,550,225 rows and $9,594,284,292**. This spec derived both by subtraction; NEU-2152's definition of done is within 1% of them.

**Checks** (NEU-2152): `silver_operating_expenditure_key.sql` (key unique); `..._committee.sql` (committee in `committee`); `..._counted_once.sql` (no row with `parent_source_record_id` set is counted); `..._no_contribution.sql` (no `source_record_id` is in `contribution`, `committee_transfer`, `organization_receipt` or `independent_expenditure`; the measurement found none, Q7).

**Memory.** The table holds 0.68 GiB in DuckDB for 2024, and nothing once written. The transform writes it first and drops each table once written (`WRITTEN_FIRST` in `transform/runner.py`, NEU-2152), so it is gone before `contribution`'s write, the transform's peak (Q1, Decision 7). The peak is not the sum of the tables. Build `20261121T211606Z` peaked at 27.44 GiB in that write, 12.56 GiB under the container's 40 GiB. DuckDB spilled 0.21 GiB during it, and about 1.7 GiB of the process sat outside DuckDB as it began: memory the allocator kept from earlier queries and writes. The same code's peak moves 2 GiB between runs. So a new silver table is measured by DuckDB's own figure across its model in the transform's `memory after <step>` lines, not by the run's peak (NEU-2408, `docs/capacity.md`).

### 5.2 What counts

`counted` is the one flag every total reads:

1. A row with `parent_source_record_id` set, a **sub-item**, is not counted. This includes a row that is both a sub-item and a parent, the middle of a chain: chains are 8 rows, $10,804, in 2024, and none of a chain counts but its top parent (Q3f).
2. Otherwise, a row that some sub-item names as its parent is counted, **whatever its memo code**. 30 parents are memo rows in 2024, $164,432 (Q3m). This is the one exception to "memo rows are not counted".
3. Otherwise, a row is counted when `MEMO_CD` is not `X`. That covers an ordinary payment, and a row with `BACK_REF_TRAN_ID` filled whose parent is not in the file (7,284 in 2024, 5,552 of them naming a receipt on their filing: in-kind outlays, §5.4; Q3a, Q7c).

This is the measurement's R2, "parent always" (Decision 1), applied in every cycle FEC publishes the file for.

- **Why the parent.** 80,249 parents carry 670,054 sub-items in 2024. A parent is fully itemized when its sub-items add up to it within $1.00. Fully itemized parents hold $250,483,113 of the $524,208,828 parents carry, 47.78%: under the 50% bar NEU-2149's spec set for counting sub-items instead (Q3j). Card bills are what does not add up: 28.27% of card parents' dollars are fully itemized, against 71.25% of other parents' (Q3b).
- **One rule for every cycle.** The bar is met in ten of the twelve cycles, from 51.09% (2022) to 84.68% (2008), and fails in 2016 (47.73%) and 2024 (Q2c). It is not applied per cycle: a payee's totals would be built by different rules from one cycle to the next, and the current cycle could change rules as filings arrive.
- **What it costs.** No sub-item reaches a payee: $503.0M in 2024, $250.5M of it under fully itemized parents. Card issuers keep $192,903,671 of card bills that are not fully itemized (Q3j). A payee's total is what committees reported paying that name directly.
- **Against FEC's own rule** (non-memo rows), parent always differs by $194,596 in 2024 (Q3l, Q3m).
- **Sign: as filed** (Decision 4). A negative row subtracts, and nothing is negated or dropped for its purpose. Negative rows net −$191.5M of 2024's counted spending, $109.1M of it super PACs moving a payment to Schedule E, which then counts once, in `independent_expenditure`. Counting every amount positive would add $383.1M, and dropping the negatives $191.5M (Q10g). This is the contract's "refunds and offsets net out".
- **Against FEC's reported figure.** At the 9,909 committees with a reported figure above $0, counted spending is $9,594,311,329 against $9,916,558,902 reported: the median committee is at 98.76%, and 63 are more than 1% over, by $1.09M (Q11). Itemized spending sits below the reported figure by design: payments of $200 or less in a year are unitemized. Parties are at 83.83%: the file has no row on Form 3X line 21(a), their shared federal and nonfederal spending (Q1d, Q11b).

### 5.3 Spending category

Every row has one `spending_category` (`CONTEXT.md`), counted or not, from this list:

| Slug | Holds |
|---|---|
| `media` | Paid advertising in broadcast, cable, satellite, radio, print and out of home, its production and placement; an ad or "media" buy whose medium is unnamed |
| `digital` | Online advertising, text and email messaging, websites and hosting, digital organizing and consulting, campaign data and voter-file services |
| `mail` | Direct mail and printed material: design, printing, postage and lettershop, whether it persuades voters or asks them for money |
| `fundraising` | The cost of raising money: fundraising consultants and commissions, online fundraising, list rental and acquisition, telemarketing, merchandise, a fundraising event's costs where the purpose names fundraising |
| `payroll` | Pay to staff and its costs: salary, payroll taxes and withholding, benefits, payroll processors |
| `consulting` | General, political, strategic, management and communications consulting whose purpose names no other category |
| `field` | Voter contact in person and by phone: canvassing, field and relational organizing, voter registration, paid calls to voters |
| `polling_research` | Polling, surveys and focus groups, and opposition and policy research |
| `travel` | Air and ground travel, lodging, mileage, meals while travelling |
| `events` | Putting on an event: venue, production and staging, audio-visual, catering, advance |
| `administrative` | Running an office: rent, utilities, software, equipment, supplies, insurance other than staff's, taxes other than payroll's, security |
| `legal_compliance` | Legal services, compliance, accounting and FEC reporting |
| `transfers_fees` | Money passed on (transfers, contributions, donations, refunds, loan repayments) and fees charged per payment processed: merchant, card-processing, conduit and bank fees |
| `credit_card` | A card bill, counted as the bill: what it bought is itemized, if at all, only in sub-items |
| `other` | Anything else, and a purpose that names nothing bought (`SEE MEMO`, `OPERATING EXPENDITURE`) |

The milestone's 11 became 15 by the 2% bar NEU-2149's spec set: `mail` (7.39% of the labelled set's dollars), `field` (2.62%), `polling_research` (2.62%) and `credit_card` (2.38%) (Q8f). The definitions and the eleven tie-breaks (T1 to T11) are the measurement's Q8; the classifier follows them.

**Precedence**, first that applies:

1. **The purpose rule** (NEU-2153): an ordered list of patterns over the purpose, upper-cased, trimmed and with runs of whitespace made one space; the first match wins. `category_source = 'purpose_rule'`.
2. **A trusted FEC code**: 002 `travel`, 004 `media`, 005 `polling_research`, 011 `transfers_fees`, 102 `media`, 106 `polling_research`. `category_source = 'fec'`.
3. `other`, with `category_source = 'unclassified'`.

- **Why the purpose first.** `CATEGORY` is filled on 28.94% of counted rows and 16.20% of counted dollars (Q8a), and code 001 is a catch-all: filers write it on payroll ($121.1M), media ($65.8M), digital, mail, fundraising, consulting and legal work alike, so the labels agree with it on 3.57% of its $511,096,243 (Q8g, Q8h). The six trusted codes agree with the labels on 84.98% to 100% of their dollars. Even 004 cannot tell `digital` from `media`, which the purpose can.
- **Codes not trusted**, read by purpose alone: 001 (3.57%), 003 (64.58%), 006 (74.95%), 007 (51.75%), 101, 104 (6.82%), 107 (16.58%), and 008, 009, 010, 012, 103 and 105, which have too few labelled dollars to judge (Q8g). Trusting another code is a measured change.
- `fec_category` keeps FEC's code whatever the precedence did with it. FEC's 19 codes and what each means are the measurement's Decision 5 table.
- The test set is `tests/fixtures/spending/purpose_labels_2024.csv`: 200 purposes holding 76.75% of counted dollars, 35 of them judgement calls with reasons. The rule (`fundlens.transform.spending`, NEU-2153) classifies all 200 as labelled, 100% of their dollars against a 90% bar; `tests/unit/test_spending.py` asserts the score and lists any miss. The rules were written with the set in view, so that is a training score: the check on the purposes nobody labelled is the share left `unclassified`, which every transform logs. On FEC's 2024 file, read with §5.2's counting rule outside the pipeline (NEU-2153, 2026-11-21; repeated rows and superseded filings not dropped), it is 3.79% of counted dollars, $363.9M, against the 10% bar; the trusted codes decide 0.11%. Most of it names nothing bought: in-kind outlays ($53.3M on `IN-KIND CONTRIBUTION` alone) and crypto received ($63.5M on three rows), `SEE MEMO` and its variants, and bare `REIMBURSEMENT`.
- A purpose that names nothing bought (`SEE …` at its start, `IN-KIND` anywhere, crypto `NOT LIQUIDATED`, `OPERATING EXPENDITURE`) stops the rule unmatched, so a trusted code still decides it. A purpose naming an in-kind outlay is `other` whatever else it names (T11), unless a trusted code decides it; an in-kind outlay by structure alone (§5.4) takes its purpose's category, since it keeps its category.

**Method note** (for the methodology page). Every operating expenditure gets one of fifteen spending categories. FEC's own category code is blank on most spending and, where filled, its commonest code is a catch-all filers put on payroll, ads and legal bills alike, so fundlens reads the purpose the filer wrote instead: an ordered list of word patterns, tried first to last on the purpose in capitals, the first that matches deciding. The order settles what a purpose naming two things is: what the money was for beats the channel it went through ("digital fundraising" is fundraising), a named kind of consulting is that kind ("media consulting" is media), and pay, per-payment fees and card bills are recognized before anything else. Where the purpose says nothing about what was bought, FEC's code decides if it is one of the six codes that agree with hand-labelled purposes on about 85% or more of their dollars (travel, advertising, polling, contributions, and the presidential media and polling codes); otherwise the payment is "other". The rules were checked against 200 hand-labelled purposes holding three quarters of 2024's spending, and classify all of them as labelled; under 4% of 2024's counted dollars end up "other" for want of a rule or a trusted code. A card bill is its own category: what the card bought is listed under it, if the filer itemized it, and not counted again. Each payment's `category_source` says which of the three decided it.

### 5.4 Payees

- **Payee key** (`CONTEXT.md`, ADR-0012). `payee_key = organization_key(payee_name)`, the function organizations use: `normalize_employer`, falling back on the cleaned name. Exact grouping, no linkage, across committees and cycles. 105,313 raw names become 98,975 keys in 2024; the top 100 keys hold 52.37% of counted dollars and the top 1,000 hold 80.26% (Q9a). Read by eye, the top 100 hold no wrong merge and three split firms (`AX MEDIA` and `AXMEDIA`; `TEAM DIRECT` and `TEAMDIRECT`; `MISSIONWIRED`, `ANNE LEWIS STRATEGIES` and `ANNE LEWIS STRATEGIES LLC DBA MISSIONWIRED`, and a fourth key, `MISSION WIRED`, outside the top 100), each joined by an alias in `resolve/aliases.yaml`, filed as a Bug from NEU-2160's payee review (Q9b). That review's scan of the top 1,000 keys with spaces removed found nine more firms written with and without a space (`ONMESSAGE`, `WINRED`, `AB DATA`…) and five whose legal name, trade name and DBA spelling are separate keys (`IMPACT RESEARCH` is also `ALG POLLING`). NEU-2463 aliases all fourteen; `WINRED` and `WINRED TECHNICAL SERVICES` stay two firms.
- **Payee rows.** The rows payee figures read: `counted`, `payee_key` not NULL, `is_in_kind` false. "Payee dollars" below are their net amount.
- **A person** (`payee_is_person`, per row): `entity_type` is `IND` or `CAN` and the name's last word is no strict legal suffix (`has_strict_legal_suffix`, NEU-2580); or it is blank, the row has a name, and the payee classifier `is_payee_organization_name` (NEU-2541) does not call the name an organization. 37,072 keys and $547.3M are `IND` in 2024 (Q9f). `ENTITY_TP` is filled on 99.98% of dollars from 2020 and blank on 9.6–29.5% in 2006–2018 (Q2d). The payee classifier is the contributor classifier `is_organization_name` (v1 §4, NEU-2132), or a name whose last word, or a word before `PAC` or `DBA`, is a strict legal suffix or a payee suffix (`PC`, `PA`, `NA`, `PAC`, `PLC`, `CO`, `COMPANY`, `ASSOCIATES`, `ASSOC`, `ASSOCS`, `GROUP`, `LP`, `PLLP`, and the typos `LNC`, `LLN`, `ICN`, `LLCQ`, `LLX`, `LL` and `LIC`). Its words are the contributor classifier's, but for two readings (NEU-2566): `N` and `A` at the end split by a comma alone are `NA` (`CHAIN BRIDGE BANK, N,A`), and a last word that is `CO` fused to a strict legal suffix is that suffix (`FLANAGAN,FULKERSON&CO.LLC`, whose period is deleted). The contributor classifier alone failed NEU-2180's gate on 2018: its comma rule took firms written with a comma and a suffix for persons (`CHAIN BRIDGE BANK, N.A.`, `VERDOLINO & LOWEY, P.C.`, `DEMOCRACY ENGINE, INC. PAC`), and 345 of the 431 keys with blank-type rows it read as a person's lost their page on 2018's dollars. It is not widened in place, since it classifies contributors too, as V8 measured it. Measured on 2018's held silver on 2026-11-27 ([payee-names-2018.md](../measurements/payee-names-2018.md), NEU-2541): on filed rows the payee classifier reads 0.70% of person dollars as organizations' (the contributor classifier: 0.70%) and 0.37% of organization dollars as persons' (0.68%). On 2018's dollars alone it gives 36 keys their page back ($2.96M) and takes none. `CPA` and `BANK` are out: on 2018's filed rows `CPA` ends people's names (67% organization dollars), and `BANK` ends no organization's the contributor classifier misses. NEU-2566 added `LP` and the last five typos, and the two readings, on 2018's rebuilt silver on 2026-11-28: each moves names that are at least 98% organization dollars on filed rows, or no filed person's dollar at all. `LP` ends people's names in `indiv`, but among payees its filed rows are 99.99% organization dollars. `N` and `A` split by anything else are out: 15% organization dollars, since `N/A` is a placeholder filers type as a person's name (`OTHER, N/A`). With them, on filed rows the payee classifier reads 0.70% of person dollars as organizations' and 0.29% of organization dollars as persons'. On 2018's dollars alone they give 13 more keys their page back ($200,386) and take none. What is left is firms whose name ends in no suffix at all (`LNEMARK, PRINTING`, `DEPT OF TREASURY, IRS,`), which only the comma rule could reach, and typos not yet seen (`, NIC.`). 2012, which NEU-2541 and NEU-2566 named, had no `operating_expenditure` silver to measure either time. NEU-2567 added `PLLP` on 2018's and 2016's silver on 2026-11-28: it moves no filed row, and gives 2016's `LOCKRIDGE, GRINDAL, NAUEN, P.L.L.P.` its page back ($33,189). Reading the word before a trailing `THE` (`SAHL COMPANY, THE`) was left out then, on 2018's and 2016's rows alone: organization dollars were 85.84% of the filed dollars it moved, since filers typed `IND` on firms such as `KEENAN GROUP INC, THE`. NEU-2570 measured it again over four cycles (below). The gate's figures are unchanged: 0.70% and 0.29% on 2018's filed rows, 1.59% and 0.35% on 2016's. NEU-2570, measured on 2012–2018's silver on 2026-11-29, added two readings: `P` and `C` at the end are `PC` (`LATTIMORE BLACK MORGAN & CAIN, P. C.`), and the word before a trailing `THE` is read as the suffix (`SAHL COMPANY, THE`), 98.39% organization dollars over four cycles. Together they give 6 keys their page back ($747k) and take none. A strict legal suffix inside a name (`SCRP MEDIA, INC. MEDIA`, $16.0M in 2012) is not read: filers type `IND` on firms (`INC, ON MESSAGE`), so its filed rows are 87.63% organization dollars. NEU-2571, measured on 2010–2018's silver on 2026-11-29, added `ASSOC` and `ASSOCS`, `ASSOCIATES` abbreviated (`GREER, MARGOLIS, MITCHELL, BURNS & ASSOC`, $14,952,180 in 2010): 99.96% and 100% organization dollars on the filed rows they move, whose only `IND` rows are two associations typed `IND`. They give 5 keys their page back ($15,056,885) and take none; on 2018's filed rows the gate's figures are 0.70% and 0.28%. `ASSOCIATE` moves no name in those cycles and is out. NEU-2580, measured on every cycle's silver on 2026-11-29, lets a strict legal suffix outrank a filed `IND` or `CAN`: the RNC typed 37,720 of its 2004 spending rows `IND` ($70.0M), firms among them (`CENTRUM GBF LLC`, `MARKET STRATEGIES, INC.`), which put 2004's `persons_read_as_organizations` at 21.33. It moves 5,739 filed rows ($17.0M), 79.10% of the dollars on keys another filer typed as an organization, and none of the largest names it moves is a person's; it gives 316 keys their page back ($4.33M) and takes none. A bare surname typed `IND` (`SHEA`) stays a person's. People written `FIRST LAST` on untyped rows (`JOHN MCGOVERN`) are read as firms' by the comma rule, and no name rule tells them from two-word firms: a given name and one more word moves filed dollars that are 99.68% organizations' (`LEFT HOOK`, `AB DATA`) and would take 1,584 pages. 2004's are on the no-page list instead (below). **Measured** by NEU-2180 on each cycle's live build, the rule as it was deployed when the cycle was built: on filed rows the payee classifier read as organizations' 0.70% of person dollars and as persons' 0.37% of organization dollars on 2018 (`20261128T045110Z`); 1.59% and 0.35% on 2016 (`20261128T183350Z`); 0.08% and 0.83% on 2014 (`20261128T204719Z`); 0.33% and 0.54% on 2012 (`20261128T215635Z`); 0.34% and 1.25% on 2010 (`20261129T011704Z`); 0.40% and 0.82% on 2008 (`20261129T050234Z`); 0.62% and 1.70% on 2006 (`20261129T061337Z`); and 21.33% and 1.42% on 2004 (`20261129T182040Z`). 2004's first figure is the RNC's typing, not the classifier's: without `C00003418` it is 4.83%, and the firms among its `IND` rows are what NEU-2580's suffix rule reads.
- **A key with no page.** A payee key has no `payee` row, no `payee_id` and no search entity when more than half of its payee dollars, over every cycle in gold, are on person rows, or when it is listed in `fec/payee_no_page.csv`. Its rows are counted and listed on the committee that paid them like any other. The list is vendored and hand-kept, one `payee_key` per row with a `reason`, seeded from Q9e's sixteen candidates (`UNITEMIZED …`, `PAYROLL`, `PETTY CASH`, `CASH`, `ATM`, `CASH WITHDRAWAL` and their variants: about $270,000 in 2024), each read before it is listed: `VARIOUS PRESSURES` may be a firm. NEU-2155 creates it; NEU-2160's review adds to it. NEU-2580 adds 497 people written `FIRST LAST` on 2004's untyped rows ($1.33M in 2004), each read by eye, whose page came only from the comma rule reading them as firms'. A person whose page comes from rows filers typed `ORG` (`JOHN MCGOVERN`, $539,448 typed `ORG` in 2006–2008) is not listed: a filed type is taken as written, and such a person keeps the page (ADR-0013).
- **An in-kind outlay** (`CONTEXT.md`; `is_in_kind`): a row with `BACK_REF_TRAN_ID` filled and no parent in the file, or a row whose purpose, upper-cased, names a gift received: it matches `IN[- ]?KIND` but not `IN[- ]?KIND CONTRIBUTIONS? MADE` or `\bFOR\b.*\bIN[- ]?KIND CONTRIBUTIONS\b` (an in-kind contribution the committee made, or pays ahead for), or it names crypto received (`\b(BITCOINS?|ETHER(EUM)?|USDC|RIPPLE|CRYPTO\w*)\b.*\bRECEIVED\b`, `RECEIVED,? (NOT )?LIQUIDATED`, `NOT LIQUIDATED`; NEU-2464). It keeps its `counted` and its category, and is in no payee figure: its payee is the gift's giver. 5,552 of 2024's 7,284 parentless sub-items ($18,833,378) name a receipt on their own filing, mostly `indiv` 15 and 10 and `oth` 15Z and 18G (Q7c); the other 1,732 ($1,327,593) are flagged on the same structure. A row whose `BACK_REF_TRAN_ID` is its own `TRAN_ID` names nothing, so it is no in-kind outlay, as the measurement counted those rows (NEU-2152). On ordinary rows, 'IN-KIND CONTRIBUTION' is 458 rows and $53.3M, and two single rows hold $23.0M in bitcoin and $15.5M in USDC (the labelled set). On 2024's first published build with spending (`20261122T205402Z`), the structural rule flags 6,973 counted rows ($19,625,238) and the pattern alone 14,454 ($139,958,524). Of the pattern's 20 largest rows, 16 are gifts and 3 are payments the committee made ("IN-KIND CONTRIBUTION MADE", an advance "FOR FUTURE INDEPENDENT EXPENDITURES & IN-KIND CONTRIBUTIONS": $1,339,000); one is unclear. A purpose avoiding the words is rare: at most 1,000 payee rows and $27,585,850 (0.29% of payee dollars) read as a gift received. But the 20 largest of them are all crypto received ('24,999,995 USDC RECEIVED, NOT LIQUIDATED' first), which the pattern misses. NEU-2464 widened it both ways, to the rule above (`docs/runbooks/spending-run.md`, Log 2026-11-22). The payment exclusion asks for `IN-KIND CONTRIBUTIONS`, plural, after `FOR`, so a gift's purpose naming what it was for stays a gift (`MEALS FOR VOLUNTEERS - IN-KIND`, `MEALS FOR VOLUNTEERS - IN-KIND CONTRIBUTION`), at the cost of a singular payment wording (`PAYMENT FOR IN-KIND CONTRIBUTION TO …`) still read as a gift; none is among the review's rows. `IN-KIND: GOTV ADVERTISING`, the unclear row, stays a gift.
- **The payee lookup** (ADR-0013, NEU-2581). A key with no page is found by name across committees: `GET /v1/payee-lookup?q=` (NEU-2676) matches `payee_lookup.payee_key` (§5.5) by trigram word similarity, as `/v1/search` does. It returns up to 20 keys, best match first and then the most money, each with its match score, its total, its count of groups and up to 100 groups, one per committee and cycle, newest cycle first and then most first: no 2024 key has more than 25 (§5.5). The `/search` page shows them under "Paid by committees" (NEU-2677). A key is a name, not a person: the response and the page say so, and the reader judges whether two rows are one person, as on FEC's own search of committee spending. It shows city and state, with no ZIP or street. It covers every key with no page, with no dollar or committee minimum. The route and the `/search` page send `X-Robots-Tag: noindex`.
- **A card issuer is a payee like any other.** `AMERICAN EXPRESS` is 2024's third-largest key, $195.2M from 632 committees (Q9b). Its total is bills, not purchases, and the methodology page says so.
- **A conduit as payee.** ActBlue is paid $136.0M and WinRed $115.8M, nearly all fees per contribution processed, `transfers_fees` (Q10a, Q10b). They are payees by name, as any committee that appears as one is (four of the top 100 keys): no link to a committee page.
- **`payee_id`**: the first 16 hexadecimal characters, lower case, of the SHA-256 of `payee_key` (UTF-8). It is a page's address and nothing else. It changes when the key does (ADR-0012).

### 5.5 Gold

Adds to v1 §7.1. Every amount is net: counted rows' amounts added as filed. A counted row filed with no amount (silver's NULL) is $0 in every gold figure: a committee, category, candidate or payee key whose counted rows all have no amount totals $0, never NULL, so it lists like one netting to $0 (NEU-2569). Silver keeps the blank.

| Table | Added or new | Built by |
|---|---|---|
| `committee_cycle` | `total_operating_expenditures`: the committee's counted rows, in-kind outlays included | NEU-2154 |
| `committee_spending_category` | `(committee_id, cycle, category, amount)`, key the first three: the committee's counted rows by `spending_category`. A category with no counted row has no row; one netting to $0 or less is kept, so the rows add up to `total_operating_expenditures` | NEU-2154 |
| `committee_top_payee` | `(committee_id, cycle, rank ≤ 100, payee_key, payee_id, name, amount)`: payee rows grouped by key, ranked by amount then key; a key netting to $0 or less is left out. `name` is the key's reported spelling with the most payee dollars in the cycle, chosen as `committee_top_organization.name` is. `payee_id` is NULL for a key with no page (§5.4) | NEU-2154 |
| `candidate_cycle` | `total_operating_expenditures`: counted rows by silver's `candidate_id` | NEU-2154 |
| `race_candidate` | `total_operating_expenditures`: the candidate's `candidate_cycle` value | NEU-2154 |
| `race` | `total_operating_expenditures`: the sum over its candidates | NEU-2154 |
| `payee` | `(payee_id, payee_key, display_name, city, state, total_all_cycles, first_cycle, last_cycle)`, key `payee_id`, `payee_key` unique: one row per key with a page and at least one payee row. Each display column is chosen on its own by most payee dollars over every cycle, as `donor`'s are (v1 §6.7). With a state's payments, federal ones come first, for these and for whether the key has a page (state foundation spec §3.4) | NEU-2155 |
| `payee_cycle` | `(payee_id, jurisdiction, cycle, total, committee_count)`, key the first three | NEU-2155 |
| `payee_top_payer` | `(payee_id, jurisdiction, cycle, rank ≤ 100, committee_id, candidate_id, amount)`: the jurisdiction's committees that paid the payee most in the cycle, ranked by amount then `committee_id`; one netting to $0 or less is left out. `candidate_id` is the rows' silver `candidate_id`, the one with more of the amount where a handoff gives two, NULL when none | NEU-2155 |
| `payee_lookup` | `(payee_key, cycle, committee_id, candidate_id, name, city, state, amount, payment_count)`, key the first three: payee rows of every key with no `payee` row (§5.4), grouped by committee and cycle. A group netting to $0 or less is left out. `candidate_id` follows `payee_top_payer`'s rule, and `name`, `city` and `state` are each the group's value with the most payee dollars, then the first in order. `payment_count` is the group's payee rows. `GIN (payee_key gin_trgm_ops)`. Serves the payee lookup (ADR-0013). Measured on build `20261130T093124Z` (2026-12-01): 503,539 rows over every cycle, 34,785 in 2024; 106 MiB with its GIN index (52 MiB of it); built in 2.6 s. In 2024 no key has more than 25 rows, which bounds NEU-2676's per-key cap | NEU-2675 |
| `search_entity` | `kind = 'payee'`: `id` is `payee_id`, `name` is `display_name`, `aliases` the key's other reported spellings, most payee dollars first, `weight` is `total_all_cycles` | NEU-2155 |

- **NULL, never 0, where there is no counted row.** `total_operating_expenditures` is NULL for a committee or candidate with no counted row in the cycle, and for a race none of whose candidates has one. So a cycle before 2004, and one whose live build lacks the table (§2, older builds), reads as "not available", not as nothing spent (NEU-2158 shows it so). A committee whose counted rows net to $0 has 0.
- **The handoff.** `candidate_cycle` follows silver's dated credit: of `C00703975`'s 2024 spending, what is dated before 2024-07-21 is Biden's and the rest Harris's. `reported_operating_expenditures` is whole Harris's (§4.3), so the two are not comparable for either candidate, and no ratio of them is stored. `04_contribution.sql`'s rule, as written, credits an undated row to the candidate the committee was handed to, Harris; NEU-2152's fixture holds silver to it. `oppexp` has no undated row in 2024 (Q1a).
- **A campaign turned PAC** counts whole, as its itemized receipts do (§4.3).
- Spending is in no receipt total, no `cycle.total_amount`, no donor figure and no top-donor, top-organization or top-committee list.
- The three split firms and a firm paid under a person's name are known gaps, not bugs of the gold tickets.
- **Checks** (gold): a committee's `committee_spending_category` rows add up to its `total_operating_expenditures`; every `committee_top_payee`, `payee_top_payer` and `payee_lookup` amount equals its silver sum, and a `payee_lookup` row's `payment_count` its silver rows; ranks are contiguous (`gold_rank_contiguous.sql`); `payee_id` is unique and `payee_key` is unique in `payee`; no `payee` row's key is in `fec/payee_no_page.csv`; no `payee_lookup` key is in `payee` and no `payee_lookup` row nets to $0 or less, and every group of silver's payee rows netting above $0 whose key has no page is a `payee_lookup` row, so every key is in `payee` or `payee_lookup` unless every one of its groups nets to $0 or less.

### 5.6 Reconciliation

Adds a second `measure` to §4.5's table: `operating_expenditures`. `fundlens` is `committee_cycle.total_operating_expenditures`, `reported` is `reported_operating_expenditures`, `ratio` is `fundlens ÷ reported`. A committee is listed by §4.5's rule: `reported` not NULL and `fundlens − reported > 0.01 × reported`; a reported 0 beside counted spending is listed with `ratio` NULL; no dollar floor; over only. Conduits are not left out: the exclusion is the receipt measure's. 2008 on, since no earlier file has the measure (§4.7). Never failing the build. Built by NEU-2154.

On the measurement's figures, 2024 would list 63 committees over by $1.09M, and 12 with a reported $0 beside counted money: Q11c's 16 less the 4 with no reported figure at all, which are not listed (Q11a, Q11c, Q11e). No shortfall is listed: itemized spending sits below the reported figure by design (§5.2).

### 5.7 What each cycle range has

| | 2020– | 2006–2018 | 2004 | 1980–2002 |
|---|---|---|---|---|
| `operating_expenditure` | yes | yes | yes | an empty partition (§2) |
| Counting rules (§5.2) | as written | as written | as written | — |
| A person by `ENTITY_TP` | filled on 99.98% of dollars | blank on 9.6–29.5% of dollars: the payee name classifier decides (§5.4) | blank on 2.6% | — |
| `reconciliation` measure | yes | from 2008 | no | — |

Every cycle has the same three lines, the same parent and sub-item links (92–99% of rows with `BACK_REF_TRAN_ID` have their parent in the file) and no paper rows (Q2, Q4c). Memo dollars are 21.22% of 2004's file against 5–8% later; its parents are fully itemized for 79.71% of their dollars, so its memo rows mostly restate their parents (Q2b, Q2c). Senate campaigns filed on paper until 2018 and their operating expenditures are not in the file at all (Q4): a gap in FEC's bulk data that M5 leaves, since it does not read FEC's paper archive (§9).

### 5.8 Dataset and older builds

`operating_expenditure` joins the public dataset (§8): NEU-2152 adds it to `DATASET_TABLES`, `columns.yaml`, the schema, the changelog, the README and `paths.BACKFILL_PENDING` in the PR that builds it. Its README entry says: sum only rows where `counted` is true; a sub-item is shown under its parent and never added to it; `payee_key` is a normalized name, not an id (ADR-0012); and spending is never to be added to `contribution` amounts. `spending_category` and `category_source` are NULL in a build made before NEU-2153.

## 6. Outside spending (M3)

Every kind of spending on a race by someone other than the campaign: independent expenditures by committees and non-committee spenders, with the 24/48-hour file's late and missing reports (2010–), electioneering communications (2010–), corporations' and unions' communication costs (2010–) and party coordinated expenditures, shown by kind on race and candidate pages. Builds on v1 §4's `independent_expenditure` (NEU-2057) and its pages (NEU-2058).

**Shared contracts:**

- `outside_spending_kind` ∈ {`independent_expenditure`, `electioneering_communication`, `communication_cost`, `party_coordinated`}, the names gold and the API use. Support or oppose where the source gives it: an electioneering communication has none, and a party coordinated expenditure is always in support. Silver's `independent_expenditure.kind` keeps v1's values (`ie`, `communication_cost`, `coordinated`).
- `pas2` is the source for independent expenditures, by committees and by non-committee spenders alike, and for communication costs and party coordinated expenditures. The 24/48-hour file adds two things only, never by matching rows: the rows of a spender `pas2` holds no independent expenditure for, behind the hoax screen; and the rows of a spender with a track record (§6.3) dated after its last periodic report, until a periodic report covers them. A row on a filing an amendment replaced is never read.
- An electioneering communication naming several candidates is split equally among them (FEC's `CALCULATED_CANDIDATE_SHARE`, as filed). Every row counts but a disbursement's copies; the file cannot show an amendment, so none is applied.
- A spender is a row of `committee`, whatever it is. Spending by anyone `cm` lacks is counted nowhere.
- Outside spending is never a contribution and never in a candidate's receipts.

The rules below were written by NEU-2163 (`docs/specs/NEU-2163-outside-spending-spec-section.md`, which holds each decision's rejected alternatives). "Q" and "Decision" numbers are NEU-2162's measurement's (`docs/measurements/outside-spending-2024.md`). A rule that rests on no measurement says "asserted, not measured" and names the ticket that checks it.

### 6.1 The four kinds and their sources

| Kind (gold, API) | Silver | Source | Side | 2024 |
|---|---|---|---|---|
| `independent_expenditure` | `independent_expenditure`, `kind = 'ie'` | `pas2` 24A and 24E; the 24/48-hour file by §6.3 | `S` or `O` | 73,841 rows, $4,422,382,849 from `pas2` (Q4); $1,001,297 added (Q6) |
| `communication_cost` | `independent_expenditure`, `kind = 'communication_cost'` | `pas2` 24F and 24N; `CommunicationCosts` for two columns | `S` or `O` | 799 rows, $7,157,987 (Q8) |
| `party_coordinated` | `independent_expenditure`, `kind = 'coordinated'` | `pas2` 24C | always `S` | 812 rows, $89,161,724 (Q10) |
| `electioneering_communication` | `electioneering_communication` | `ElectioneeringComm` | none | 67 rows, $9,442,374 (Q9) |

- **A spender** (`CONTEXT.md`) is whoever made the spending, held in `committee_id` in both tables and always a committee of the cycle in silver `committee`. A **non-committee spender** is one whose `committee.type` is `I` (a Form 5 filer), `C` (a Form 7 filer) or `E` (a Form 9 filer). It is derived from `committee`, never stored on a row.
- **Non-committee spenders are in `pas2`.** 153 Form 5 filers hold $84,903,413 of 2024's counted independent expenditures, and `pas2` matches a spender's reported figure within 1% for 142 of 199 (Q2d, Q2f; Decision 1). Every electioneering spender of 2024 is type `E` and every communication-cost spender type `C` (Q9a, Q8).
- **A spender `cm` lacks is counted nowhere**, in either table. In 2024's 24/48-hour file that is 8 spenders: seven hoax filers ($33,921,014,570) and Casey Family Farms' one Form 5 line ($64,107) (Q2b).
- **`pas2` holds an independent expenditure once**, from the periodic report: no counted row is on a 24- or 48-hour report, and none is on a filing the 24/48-hour file holds (Q4). So v1's totals count nothing twice.
- **No kind overlaps another.** The one overlap in 2024 is $1,451: two electioneering rows a spender's affiliate also filed as independent expenditures (Q11; Decision 8). No rule is applied.
- **The candidate a row names**, in every kind, is v1 §4's: the id the row gives, or the id it is an alias of, when it is a candidate of the cycle; a handoff's first candidate, on a row dated on or after the handoff or undated, is its second. `fec/ie_candidate_corrections.csv` is keyed by `SUB_ID`, so it applies to `pas2` rows alone. `race_id` is that candidate's race. A row naming no candidate of the cycle is kept with both NULL, and counts in its spender's total alone.

### 6.2 Silver `independent_expenditure`

`sql/silver/10_independent_expenditure.sql`, v1's model (NEU-2057), extended by NEU-2165 and NEU-2167. Key `(cycle, source, source_record_id)`, unchanged. v1's twelve columns keep their order and meaning; six are appended. `source_record_id` is text for every row, a `pas2` row's its `SUB_ID`'s digits, since a 24/48-hour row has no `SUB_ID` (NEU-2165, decided 2026-11-24): a retyping, the dataset's one breaking change of this section (§6.7). Rejected: a synthetic negative integer for a 24/48-hour row, which keeps the type and loses the key's meaning.

| Column | `pas2` rows | 24/48-hour rows (§6.3) | Added by |
|---|---|---|---|
| `cycle`, `source`, `jurisdiction` | as v1 | the same | — |
| `source_record_id` | `SUB_ID` | `<file_num>:<tran_id>` | NEU-2165 |
| `committee_id` | `CMTE_ID` | `spe_id` | NEU-2165 |
| `candidate_id`, `race_id` | §6.1's rule on `CAND_ID`, corrections applied | §6.1's rule on `cand_id` | NEU-2165 |
| `support_oppose` | by type, as v1 | `sup_opp` when it is `S` or `O`, else NULL | NEU-2165 |
| `amount` | `TRANSACTION_AMT`, whole dollars | `exp_amo`, with its cents | NEU-2165 |
| `date` | `TRANSACTION_DT` | `exp_date`, or `dissem_dt` where it is blank | NEU-2165 |
| `transaction_type` | as filed | NULL: the file has none | NEU-2165 |
| `kind` | by type, as v1 | `ie` | NEU-2165 |
| `source_file` | `pas2` | `ie_24_48` | NEU-2165 |
| `payee_name` | `NAME` | `pay` | NEU-2165 |
| `purpose` | NULL: `pas2` has none | `pur` | NEU-2165 |
| `dissemination_date` | NULL | `dissem_dt` | NEU-2165 |
| `communication_type`, `communication_class` | `COMMUNICATION_TP` and `COMMUNICATION_CLASS` of the `CommunicationCosts` row with the same `SUB_ID`, for a `communication_cost` row; else NULL | NULL | NEU-2167 |

- **`pas2` rows are v1's, unchanged**: the same rows, amounts, candidates and kinds. Memo lines stay dropped (282 coordinated lines, $1,414,204, in 2024, Q10b; no 24F or 24N line is a memo line, Q8).
- **Amounts.** `pas2` writes whole dollars (Q4h); the 24/48-hour file carries cents. Each is kept as its file gives it, a negative one included.
- **Dates.** 25,780 of 2024's 24/48-hour rows have no `exp_date` and 14,141 no `dissem_dt`; none lacks both (Q1). A spender's impossible year is kept as filed: dissemination dates run from 2004 to 2042.
- **A row with no side.** One added row of 2024 ($85) has a blank `sup_opp` (Q6d). It is in its spender's total and in no candidate's or race's figure, since those are by side.
- **Communication costs.** Every row of the CSV is a `pas2` 24F or 24N row under the same `SUB_ID`, filer, filing, `TRAN_ID` and candidate, in every cycle 2010–2026 but one 2022 row, and the amounts are equal once the CSV's cents are dropped (Q8c, Q8l, Q12g; Decision 5). `pas2` holds 20 rows the CSV lacks ($59,480, none naming a candidate): they count, with both new columns NULL. A CSV row with no `pas2` row adds nothing. `COMMUNICATION_TP` is `DM` (direct mail) on $6.19M of 2024 and `COMMUNICATION_CLASS` `M` on $7.05M; both are kept as filed. The CSV's `PURPOSE` is never filled (Q1), so `purpose` stays NULL. Form 7's reported total is `committee_summary`'s `TTL_COMMUNICATION_COST` (65 of FEC's 68 type-`C` rows of 2024 above $0; `docs/specs/NEU-2164-outside-spending-csvs-catalogue-fixture.md` §5), which `reported_total` does not hold (§4.1), so no spender's sum is checked against it (NEU-2167). Holding it in `reported_total` is an additive change. Measured by NEU-2167 on a hand transform of 2024 on the VM (build `20261124T201924Z`, FEC's files of 2026-11-24): **799 rows, $7,157,987.00**, 779 of them with a type and class from the CSV, unchanged from NEU-2166's build `20261124T190842Z` of the same files.
- **Party coordinated expenditures.** `pas2`'s 24C rows as v1 holds them, credited to the candidate named. 43 of 2024's 47 spenders are party committees (`cm` type `Y`), and each party committee matches its `reported_total.party_coordinated` within 1% but four that report $20,650 and file $3,000 (Q10). Three spenders are no party: a House campaign ($85,250), a union PAC ($3,000) and a Democratic club ($1,287). They count as filed (Decision 7). $89,034,392 names a candidate and $88,084,906 reaches a race (Q10h). Measured by NEU-2167 on a hand transform of 2024 on the VM (build `20261124T201924Z`, FEC's files of 2026-11-24): **812 rows, $89,161,724.00**, unchanged from NEU-2166's build `20261124T190842Z` of the same files.

**Checks.** v1's five stand (`silver_independent_expenditure_key`, `_candidate`, `_correction`, `_handoff`, `_not_money`), the side-and-type check applying to `pas2` rows alone. NEU-2165 adds `silver_independent_expenditure_no_double.sql`, which fails the build on a 24/48-hour row that:

- is on a filing another row of the file names in `prev_file_num`;
- is at a spender with a counted `pas2` independent expenditure in the cycle, unless it is dated after the spender's `period_end`;
- is at a spender that has neither a counted `pas2` independent expenditure in the cycle nor a reported figure above $0.

NEU-2167 adds `silver_independent_expenditure_communication.sql`: `communication_type` or `communication_class` is set only on a `communication_cost` row.

**Every transform logs** the communication costs' rows and dollars and how many the CSV gives a type, and the party coordinated expenditures' rows and dollars (NEU-2167): the figures §6.1's 2024 numbers are checked against.

**Memory.** Measured by NEU-2165 on a hand transform of 2026 on the VM (build `20261124T180255Z`, 2026-11-24): DuckDB held 13.39 GiB after `09_reported_total.sql` and 13.40 GiB after `10_independent_expenditure.sql`, so the model and its added rows cost about 0.01 GiB, and peak resident memory stayed at 16.84 GiB across it. The transform's peak is still `contribution`'s write (26.50 GiB resident in that run), which this model does not move, so `docs/capacity.md` has no entry for it. NEU-2167's join of `CommunicationCosts` costs no more: on 2024 (build `20261124T201924Z`) DuckDB held 19.43 GiB after `09_reported_total.sql` and 19.44 GiB after `10_independent_expenditure.sql`, peak resident 25.75 GiB across it.

### 6.3 What the 24/48-hour file adds

The **24/48-hour file** (`CONTEXT.md`; `ie_24_48` in the file catalogue, 2010–) holds spenders' 24- and 48-hour reports of independent expenditures: estimates, filed within a day or two, which a periodic report later restates in `pas2` under the same `TRAN_ID` mostly, and under another id, amount or candidate id often enough (Q5). It also holds **hoax filings** (`CONTEXT.md`): sixteen rows of $100M or more hold $44.9B of 2024's $49.7B (Q1j). So the file is never a source of its own. Silver reads it in this order:

1. **Amended filings are dropped: the filing chain** (Decision 2). A row whose `file_num` is named by another row's `prev_file_num` is not read. A chain of amendments needs no walking: each filing but the last is named by its successor. 2024: 61,426 rows kept, 12,023 dropped ($1,340,305,331) (Q3).
   - `prev_file_num` names a filing of the same spender in the file for 1,169 of 1,186 amendments; 17 ($2,539,495) name one the file lacks, and two `A1` filings name none. All are kept. One original is named by two amendments, both kept ($26,315 counted twice) (Q3).
   - What the chain drops and no amendment restates under the same `tran_id` is 1,140 rows, $29,711,780: 824 of them are in `pas2`, 706 under another `tran_id` (Q3n). The amendment renumbered them.
   - Rejected: the row on the highest `file_num` per spender and `tran_id`. NEU-2162's spec fell back on it when amendments carrying under half of their original's transaction ids crossed 1% of amended dollars (1.63%, Q3h). `tran_id` repeats across a spender's filings, so it drops $439,518,994 of distinct expenditures, and it keeps less than the chain in every cycle 2010–2026 (Q3j, Q12d).
2. **A row whose spender is no committee of the cycle in silver `committee` is dropped** (§6.1).
3. **Timeliness** (Decision 4). A row dated after its spender's `reported_total.period_end` is added when the spender has a **track record**: a counted `pas2` independent expenditure in the cycle, or `reported_total.independent_expenditures` above $0.
   - The row's date is §6.2's `date`. A spender with no `reported_total` row, or a NULL `period_end`, has no row added by this rule.
   - It lasts until a periodic report covers the rows: the next build after one arrives has a later `period_end`, and the spending is then `pas2`'s. A build reads `committee_summary` and `pas2` of the same extract.
   - 2026, read live on 2026-11-24: rows after `period_end` hold $1,287,474,092 from 512 spenders, nearly all from the last three weeks of October, and `pas2` already holds 0.46% of them, under NEU-2162's 1% bar; 69% and 87% of the rows dated on or before it are in `pas2` (Q7c, Q7e). Before the track record, the rule adds $1,281,571,904 on 2026 and $28,732 on 2024.
   - **What the track record leaves out**, measured by NEU-2165 on FEC's files of 2026-11-24: rows after their spender's `period_end`, the chain applied and the spender in `cm`, came to $1,287,175,625.72. Timeliness added $1,251,481,621.45 of it (14,831 rows, 412 spenders) and left out **$35,694,004.27, 2.77%**, at 95 spenders with neither a counted `pas2` independent expenditure nor a reported figure above $0. 62 of them are super PACs (`cm` type O) and 20 type V. Most have filed no periodic report with independent expenditures yet this cycle. The largest are The Edge Action Fund ($7,018,000), Buckeye Freedom PAC ($3,844,014), Alaska Values PAC ($3,754,011) and Common Sense for America PAC ($3,644,251). NEU-2165's ticket lists all 95. That is the screen's cost on a current cycle, accepted as the screen's cost below is; their spending is `pas2`'s once they file a periodic report. On 2024 the track record leaves out one spender: Conservative Fighter PAC, 2 rows, $25,278.89.
   - No dollar cap: a spender's last three weeks can dwarf its year to date. So a hoax filer that also reports a small real figure has a track record, and its rows after its period end are added unscreened: the transform's log line, which names the largest added row and its spender, is what catches one. Accepted (NEU-2165).
4. **By spender, behind the hoax screen** (Decision 3). A spender with no counted `pas2` independent expenditure in the cycle contributes its remaining rows, those dated on or before its `period_end` or undated, when both hold:
   - `reported_total.independent_expenditures` is above $0;
   - those rows add up to no more than ten times that figure.

   A spender whose `reported_total` row has a figure but a NULL `period_end` has no row added by timeliness, so all its rows are its remaining rows (NEU-2165).

   2024: 14 spenders, 100 rows, **$1,001,297**, against $996,357 they report; 13 are Form 5 filers (Earthjustice Action $293,577, FLIC Votes $207,175, Red Wine and Blue $134,695). $251,224 reaches a race and $750,073 names no candidate (Q6d–f).
   - Unscreened it adds $43,906,446,618, of which $43,905,445,320 is from 53 spenders reporting no independent expenditure (Q6c). No kept spender's rows exceed 4.9 times its reported figure, so the tenfold test drops nobody in 2024: it is there for a hoax filer who also reports a small real figure.
   - **What the screen costs.** A real spender that reports no independent expenditure is lost: Shield PAC ($1,225,000, dated 2023), Team Kennedy ($305,101), 19 committees with $3,185,809 in all, and Form 5 filers with no reported total (Q6a–b). Accepted.
   - The measurement compared all of a spender's rows with its reported figure; this rule compares those to `period_end`, the period the figure covers. On 2024 the two differ by at most timeliness's $28,732.
   - Web-form ids (`tran_id` beginning `WFT`) decide nothing: 85 committees and two Form 5 filers filed real lines on FEC's web form in 2024 (Q2c).
5. **Every other row is not read.** That includes every row, to its `period_end`, of a spender `pas2` holds an independent expenditure for.
   - Those rows are the same spending. After every rung of the measurement's ladder, $71,450,772 of them stay unmatched, 1.62% of counted dollars, and `pas2` keeps $212,480,816 of its own unmatched; spender by spender the two balance, the file higher by $40,549,211 in all, 0.92% (Q5p, Q5r). Added by row, 2024 would gain $68,376,504 with web-form ids aside, most of it counted already.
   - **What it costs.** Where the file holds more than `pas2` for such a spender, the difference is not added: the NRCC's $14.1M of late lines in 2024 (Q5r).
   - The ladder, its fourth rung included, is the measurement's evidence that the rows are the same. No pipeline rule matches a row to a row.

**2024 on this contract.** Rows with `source_file = 'ie_24_48'` should come to the 14 spenders' $1,001,297, plus whatever timeliness adds at other spenders, at most $28,732. NEU-2165's definition of done is within 1% of $1,001,297 for the by-spender rows, with each timeliness row listed. Measured by NEU-2165 on FEC's files of 2026-11-24, the merged models over `cm`, `pas2`, `committee_summary`, `webk` and `ie_24_48`:

- **By spender:** 65 rows, $997,843.85, 13 spenders, 0.34% under $1,001,297.
- **Timeliness:** 35 rows, $3,453.50, all FORFACT, LLC (`C90018771`), a Form 5 filer whose period ends 2024-09-30. Among them is the $85.29 row with no side (§6.2).
- **Together:** $1,001,297.35, 100 rows, 14 spenders: Q6's figure exactly. The measurement counted FORFACT's rows by spender. They fall after its period end, so timeliness adds them instead, as the rule above anticipates.
- **Largest added row:** $90,000.

**Every transform logs** the rows and dollars added by each of the two rules and the largest single added row with its spender, so a hoax filing that passes is seen in the run's log.

**Model order.** The rules read `reported_total`, which exists from 2008, so `09_reported_total.sql` runs before `10_independent_expenditure.sql` (NEU-2165 swapped the two; `reported_total` reads neither `independent_expenditure` nor any model after 08). The model leaves the temporary table `ie_24_48_added`, each added row with its rule, which the transform's log line reads.

### 6.4 Silver `electioneering_communication`

`sql/silver/13_electioneering_communication.sql` (NEU-2166), from `ElectioneeringComm` (2010–). Key `(cycle, source, source_record_id)`. `source` is `fec` and `jurisdiction` `US`.

Columns, in order:

| Column | From | Notes |
|---|---|---|
| `cycle`, `source`, `source_record_id`, `jurisdiction` | `SB_IMAGE_NUM` | `<SB_IMAGE_NUM>:<n>`, `n` the row's place among its image number's kept rows, ordered by every column as filed |
| `committee_id` | `COMMITTEE_ID` | The spender |
| `candidate_id`, `race_id` | `CANDIDATE_ID` | Nullable. §6.1's rule, the handoff by `date` |
| `amount` | `CALCULATED_CANDIDATE_SHARE` | `DECIMAL(14,2)`, as filed: the row's counted money |
| `disbursement_amount` | `REPORTED_DISBURSEMENT_AMOUNT` | The whole disbursement, repeated on each of its rows. Never summed |
| `candidate_count` | `NUMBER_OF_CANDIDATES` | |
| `date` | `DISBURSEMENT_DATE` | `DATE` from `DD-MON-YY` |
| `communication_date`, `public_distribution_date` | `COMMUNICATION_DATE`, `PUBLIC_DISBURSEMENT_DATE` | |
| `payee_name` | `PAYEE_NAME` | As reported |
| `description` | `DISBURSEMENT_DESCRIPTION` | As reported |
| `image_num` | `SB_IMAGE_NUM` | |

Not held: the candidate's and spender's names and the candidate's office, state and district (`candidate` and `committee` have them), and the payee's street, city and state. There is no `support_oppose`: the filing does not say. Adding a column later is an additive dataset change.

**Rows.** Every row whose spender is a committee of the cycle in silver `committee`, except a **disbursement's copies** (Decision 6). A disbursement is the rows equal on `COMMITTEE_ID`, `SB_IMAGE_NUM`, `PAYEE_NAME`, `DISBURSEMENT_DATE` and `REPORTED_DISBURSEMENT_AMOUNT`. Its rows beyond `NUMBER_OF_CANDIDATES`, in order of `CANDIDATE_ID` and then every column, are dropped. 2024: 69 rows become **67, $9,442,374**; the 2 dropped ($38,500) are second rows of two one-candidate disbursements, each naming the candidate its first row names (Q9f, Q9i).

- **The split is FEC's, as filed.** In 2024 every row's share times its candidate count is its disbursement's amount to the cent, and multi-candidate rows are 3.48% of dollars (Q9f, Q9g). 2010, 2012 and 2018 have 28, 16 and 10 rows whose split is off by over a cent (Q12f): the share stands as filed, and no check enforces the arithmetic.
- **A disbursement with fewer rows than candidates** keeps what it has: two of 2024's two-candidate disbursements have one row each, $11,932 short of their amounts (Q9f).
- **No candidate.** 24 rows of 2024 ($2,179,759) name none: trade groups' and nonprofits' ads about an issue. One names an id `cn` lacks (`P60012143`, $32,000) (Q9e). Each is kept with candidate and race NULL, in its spender's total alone. Blank-candidate rows begin in 2016 (Q12f). So 2024's rows reaching a candidate and a race come to $7,230,615: $9,442,374 less those two figures. Measured by NEU-2166: $7,230,615.02.
- **No amendment rule.** The file has no filing number and no amendment indicator. The Form 9s support one rule, that a row restated by an amendment of the same report is one payment and a repeat across two reports is two, and the file cannot apply it (Q9p). So a restatement is counted twice: $33,750 in 2024, 0.36% (Issue One Action's `1849492` amending `1816711`), and about $73,000 in 2010. Rejected: keeping the highest image number among rows equal on spender, payee, date, amount and candidate, which is exact in 2024 and drops $3,101,798 of 2010's $71,692,553, most of it separate real reports (Q9q).
- A row whose spender `cm` lacks is dropped (none in 2024: all 25 spenders are type `E`, Q9a).
- **Three answers NEU-2166 gave**, each for a case no cycle 2010–2026 is known to hold: no `NUMBER_OF_CANDIDATES` is blank and every filled date parses as `%d-%b-%y` (`docs/specs/NEU-2164-outside-spending-csvs-catalogue-fixture.md` §5). A disbursement is told by `DISBURSEMENT_DATE` parsed, the date silver holds, so the copies check groups exactly as the model does. A disbursement whose count is blank or below 1 has no copies known and keeps every row; a count of 0 was not measured, only each cycle's largest. "Ordered by every column as filed" puts a blank cell after a filled one, as DuckDB orders a NULL.

**Every transform logs** the table's rows and dollars, the dollars reaching a race and the disbursements' copies dropped (a row of a spender of the cycle the table does not hold), the figures this section's 2024 numbers are checked against.

**Checks** (NEU-2166): `silver_electioneering_communication_key.sql` (key unique); `..._committee.sql` (spender in `committee`); `..._candidate.sql` (a candidate is the cycle's, is no alias and is no handoff's first candidate on or after the handoff; a race is its candidate's); `..._copies.sql` (no disbursement has more rows than its `candidate_count`).

NEU-2166's definition of done is within 1% of 67 rows and $9,442,374. Measured by NEU-2166 on a hand transform of 2024 on the VM (build `20261124T190842Z`, FEC's files of 2026-11-24): **67 rows, $9,442,373.94**, $7,230,615.02 of it reaching a race, and the 2 copies dropped. DuckDB held 20.12 GiB before the model and after it, so the model costs nothing measurable and `docs/capacity.md` has no entry for it.

### 6.5 Gold

Adds to v1 §7.1. Every amount is net: rows' amounts added as filed. Built by NEU-2168.

| Table | Added or new |
|---|---|
| `candidate_cycle` | `communication_cost_support`, `communication_cost_oppose`: `communication_cost` rows naming the candidate, by side. `party_coordinated`: `coordinated` rows naming the candidate. `electioneering`: `electioneering_communication.amount` naming the candidate. `ie_support` and `ie_oppose` keep v1's definition and now include the 24/48-hour rows |
| `race_candidate` | The same four, and v1's two: the candidate's `candidate_cycle` values |
| `race` | The same four, each the sum over its candidates, and `outside_spending_total`: `ie_support + ie_oppose + communication_cost_support + communication_cost_oppose + party_coordinated + electioneering`, a NULL `electioneering` as 0 |
| `committee_cycle` | `communication_cost_total`, `party_coordinated_total`, `electioneering_total`: the spender's rows of each kind, both sides, those naming no candidate of the cycle included, as `ie_total` is. `outside_spending_total`: the four added up |
| `race_top_spender` | `(race_id, rank ≤ 100, committee_id, name, candidate_id, kind, support_oppose, amount)`, key `(race_id, rank)`: one row per spender, candidate, kind and side with a row on the race, ranked by amount, then `committee_id`, `candidate_id`, `kind`, `support_oppose`. A line netting to $0 or less is left out. `kind` is one of the contract's four names. `support_oppose` is NULL for an electioneering communication. `name` is the spender's, as `race_top_committee.name` is |

- **0 and NULL.** The `pas2`-sourced fields are 0 where there is no row, never NULL, as `ie_support` and `ie_oppose` are. `electioneering` and `electioneering_total` are NULL where there is no row: a cycle before 2010 has no file, and a build may lack the table (§2, older builds), so "none" must not read as "$0". Both `outside_spending_total`s are never NULL. (All of this is a federal row's: a state's figure of a kind its build does not hold is NULL, state foundation spec §3.4.)
- **No total on a candidate.** Money for a candidate and money against them point opposite ways, and an electioneering communication points neither. A race's total is how much was spent on the race by anyone but its candidates' committees.
- **A row with no side** (§6.2) is in `ie_total` and in no candidate, race or top-spender figure.
- **A non-committee spender** is told by `committee.type` (`I`, `C`, `E`). Every spender has a `committee` row and so a page; NEU-2169 returns the flag and NEU-2170 shows the badge.
- **`race_top_committee`'s definition stands.** Its `ie` rows remain a spender's independent expenditures on the race, for and against summed, and now include the 24/48-hour rows; a row with no side is left out (NEU-2165), so they still add up to the race's `ie_support` plus `ie_oppose`. NEU-2170 decides which list a page shows.
- **The handoff** follows silver's dated rule in every kind: spending naming Biden on or after 2024-07-21 is Harris's.
- Outside spending is in no receipt total, no `cycle.total_amount`, no donor figure, no `total_operating_expenditures` and no top-donor, top-organization or top-payee list.
- **Checks** (gold): a race's six columns add up to its `outside_spending_total`; each of a race's columns equals the sum over its `race_candidate` rows; a committee's four totals add up to its `outside_spending_total`; every `race_top_spender` amount equals its silver sum; ranks are contiguous (`gold_rank_contiguous.sql`); no receipt or spending total moves on the fixture.
- **The API and pages** (NEU-2169, NEU-2170) read these fields. The itemized independent-expenditure route (v1 §7.2) scans `kind = 'ie'`, so it lists the 24/48-hour rows; NEU-2165 made its cursor carry a text key, compared as text, and its `support_oppose` and `transaction_type` nullable, and the committee page's table shows a dash for a row with no side. NEU-2169 adds `source_file`, `payee_name` and `purpose` to its rows, and a page marks a 24/48-hour row as an estimate from a 24- or 48-hour report.

**The five races.** NEU-2171 compares gold with the measurement's Q13: Ohio, Pennsylvania, Montana, Michigan and Wisconsin, per candidate and kind. Q13's "added" column is the screened by-spender rule's, and its electioneering column counts every row of the file. The two copies this contract drops ($38,500) name House candidates, so no Senate figure differs for them. This contract can differ from Q13 only by timeliness, at most $28,732 across 2024, and NEU-2171 explains any other gap. Measured by NEU-2171 on 2024's first published build with all outside spending (`20261125T021311Z`, [outside-spending-run.md](../runbooks/outside-spending-run.md) Log): every kind equal for all 16 candidates and the five races, within $1. Ohio's independent expenditures for Brown are $0.23 over Q13, the cents of one 24/48-hour row; no timeliness row reaches these five races.

### 6.6 What each cycle range has

| | 2020– | 2010–2018 | 1980–2008 |
|---|---|---|---|
| Independent expenditures, communication costs, party coordinated expenditures from `pas2` | yes | yes | yes |
| 24/48-hour rows (§6.3) | yes | yes | none: no file |
| Hoax filings in the file | $1.74B (2020) to $38.5B (2026) at spenders `cm` lacks | under $133,000 a cycle | — |
| `communication_type`, `communication_class` | yes | yes | NULL: no CSV |
| `electioneering_communication` | yes | yes; blank candidates from 2016; splits off by a cent in 2010, 2012, 2018 | an empty partition (§2) |
| `reported_total` for the screen | yes | yes | — |

No cycle breaks a 2024 rule as written (Q12; Decision 9). The screen and the track record apply in every cycle, not from 2020 alone: one rule, and a hoax filing can be filed for any cycle. The chain drops more in 2022 ($13.3B, hoax filings amended by hoax filings) and 2020 ($1.21B) (Q12d). Every CSV header equals 2024's in every cycle, and no cell of any cycle fails a cast under the catalogue's types: Q12b's 12 and 1 in 2016 and 2018 are blank `exp_amo` cells, NULL as any blank is (`docs/specs/NEU-2164-outside-spending-csvs-catalogue-fixture.md` §5). 2026's coordinated expenditures are four times 2024's ($351,217,482) with the cycle not over (Q12h). (`file_num`, `tran_id`) is unique in every cycle's 24/48-hour file, 2010 to 2026, as read on 2026-11-24 (the same spec's §5); the key check still fails a build where it is not.

### 6.7 Dataset and older builds

- `electioneering_communication` joins the public dataset (§8): NEU-2166 adds it to `DATASET_TABLES`, `columns.yaml`, the schema, the changelog, the README and `paths.BACKFILL_PENDING` in the PR that builds it. Its README entry says: sum `amount`, never `disbursement_amount`; a row has no side; a restated report may be counted twice (§6.4); and outside spending is never to be added to `contribution` amounts.
- `independent_expenditure`'s six columns are additive changes, each with a `CHANGELOG.md` entry and a `columns.yaml` description by the ticket that adds it (NEU-2165, NEU-2167). `source_record_id`'s retyping from an integer to text (§6.2) is a breaking change, in NEU-2165's entry: a cycle built before it holds integers until NEU-2180's backfill, and the gold loader's `union_by_name` reads the two as text. Its table description stops saying every row is from `pas2`. Its README entry says: tell the kinds apart by `kind`; a row with `source_file = 'ie_24_48'` is a 24- or 48-hour report's estimate, and leaves the table when a periodic report restates it, so its `source_record_id` is not stable from one snapshot to the next.
- The table is in every build, so it is no backfill-pending table. A cycle built before a column existed has no such column and reads it as NULL, as `organization_receipt.is_returned_cost` was handled (changelog, 2026-11-20), but for `source_file`, which reads as `pas2`: such a build holds `pas2` rows alone. Gold reads none of the six; the itemized route (§6.5, NEU-2169) reads `source_file`, `payee_name` and `purpose` the same way. NEU-2180's backfill rebuilds every cycle with them.

## 7. Leadership PACs and lobbyist bundling (M4)

The money around a member: the leadership PAC each sponsors (`leadership`), PACs run by lobbyists or registrants (`lobbyist`), and contributions lobbyists bundled to campaigns, parties and leadership PACs (`lobbyist_bundle`, Form 3L).

**Shared contracts:**

- A leadership PAC's money stays the PAC's: linking it to its sponsor adds a link on the candidate's page, never a dollar to the candidate's totals.
- Bundled contributions are already counted as the individuals' gifts in `contribution`. A bundled total is shown as context and is never added to a receipt total.
- A bundled total names no bundler and no donor: the file holds neither (Q8). Named bundlers are §9's.

The milestone ends with NEU-2180's backfill of every table this project adds, for every cycle FEC publishes its source for, which also empties §2's older-builds list.

The rules below were written by NEU-2173 from its measurement (`docs/measurements/leadership-lobbyist-2024.md`; spec `docs/specs/NEU-2173-leadership-lobbyist-measurement-and-spec-section.md`). "Q" and "Decision" numbers are the measurement's. The decisions marked **checkpoint** were taken with the user on 2026-11-25, after the measurement and before this section was written, where a pinned 99% bar was missed or a finding overturned a planned rule; each states the alternative rejected. The tickets planned before the files were read (NEU-2172, NEU-2174 to NEU-2179) were corrected to this section.

### 7.1 The three files

| File (catalogue) | Grain | Key | 2024 | Cycles |
|---|---|---|---|---|
| `leadership` (`data.fec.gov/leadership<yyyy>.csv`) | One leadership PAC of the cycle | `Committee_Id` | 833 rows, 833 committees, every one in `cm` (Q1a, Q2) | 2010–2026, even years only: 2008 and odd years are 404s (Q12) |
| `lobbyist` (`data.fec.gov/lobbyist.csv`) | One Form 1 a committee filed, with its lobbyist/registrant box ticked (`Y`) or not (blank) | `Link_Image` | One undated file: 14,186 rows, 2,774 committees, filed 2009-03-10 to 2026-11-24 (Q1d–e) | 2010– (the file starts in 2009) |
| `lobbyist_bundle` (`data.fec.gov/lobbyist_bundle.csv`) | One Form 3L report a committee filed, as filed: amendments are further rows | none in the file; (committee, covered period) once amendments are resolved | One undated file: 1,929 rows, 433 recipients, coverage ending 2009-04-30 to 2026-10-14 (Q1f, Q8a) | 2010– |

All three are in §3's CSV dialect; dates are `DD-MON-YY`; every cell of every cycle casts (Q1, Q12a). No file names a lobbyist, a bundler or a donor (Q8), and no bulk file gives a sponsor's candidate id: `ccl` links 18 of 2024's 839 leadership PACs to a candidate and `cm`'s `CAND_ID` is filled on 16, for 7 of the file's 545 named sponsors (Q4i–l). `leadership`'s money figures (`Cash_on_Hand`, `Total_Receipt`, `Total_Disbursement`, `Coverage_End_Date`) equal `reported_total`'s within $1 for 99.5% or more of the committees both hold and are not read (Q3; Decision 2).

### 7.2 Leadership PACs and lobbyist/registrant PACs

- **A committee is a leadership PAC in a cycle** when `cm` designates it `D` or the cycle's `leadership` file lists it (**checkpoint**; Decision 1). The two agree at 99% or more both ways in 2010, 2012, 2018, 2020, 2022 and 2024, and miss by 4 to 11 committees in 2014, 2016 and 2026 (Q12c). Rejected: the file alone, the spec's fallback for a missed bar, which leaves 1980–2008 with no leadership PACs; `D` alone, which drops up to 10 committees a cycle that the file lists with a sponsor.
- **A committee is a lobbyist/registrant PAC in a cycle** when its latest Form 1 in `lobbyist.csv` filed on or before the cycle's last day has the box ticked (rule b; **checkpoint**; Decision 6): the latest `Date_Filed`, then the higher image number in `Link_Image`. Two committees filed Form 1s that disagree on their latest day, and in both the higher image number is ticked (C00396812 on 2020-10-02, C00640573 on 2017-05-16; read from the file on 2026-11-25); the measurement broke those ties by file order, so its counts may differ from the rule by those two. A blank box is read as unticked: the file cannot show otherwise (asserted, not measured). 2010 onward; no committee is flagged before 2010. Against `cm`'s designation `B`, rule b finds 94.5–98.8% of its committees `B`, and `cm` designates 26 to 445 committees a cycle `B` that never filed a Form 1 with the box ticked, mostly super PACs, hybrid PACs and union and trade PACs: 80 in 2024 (Q7f–i). Rejected: designation `B`, of whose committees the file lacks 2–22% a cycle; rule a (any ticked Form 1 by then), which keeps a committee that has since unticked the box and finds fewer of its committees `B` in every cycle.
- Both are facts about who runs the committee (`CONTEXT.md`), told apart from the designation a page already shows.

### 7.3 Silver `leadership_pac` and `lobbyist_pac`

`sql/silver/14_leadership_pac.sql` and `15_lobbyist_pac.sql` (NEU-2175), each with `cycle, source, jurisdiction` as every table has. The list is registered by the runner as `leadership_sponsor`, the cycle's rows.

**`leadership_pac`**: key `(cycle, committee_id)`, one row per committee of the cycle's `leadership` file (2024: 833). Measured by NEU-2175 on a hand transform of 2024 on the VM (build `20261126T011839Z`, FEC's files of 2026-11-25): **833 rows, 460 with a sponsor by the rule, 324 by the list and 49 with none**, Q4d's and Q16's figures exactly; `cm` designates 6 more committees `D` that the file lacks. A file row naming no committee of the cycle has no row, and the transform logs each one it drops (NEU-2572). The file and `cm` agree on every closed cycle (Q2), but in the open cycle FEC refreshes them apart: 2026's `leadership` of 2026-11-29 listed `C00908145` (`NEZARUS`), which neither that week's `cm` nor the week before's held, and the check that every PAC is a committee of the cycle stopped that Sunday's weekly run. Such a PAC has no committee page and no money in gold, so dropping it hides nothing. Rejected: a hand-kept list of the ids to skip, which the open cycle would need most weeks.

| Column | From | Notes |
|---|---|---|
| `committee_id` | `Committee_Id` | Always a committee of the cycle (Q2, Q12c) |
| `sponsor_name` | `Sponsor_Name`, else the list's | As filed; for a blank one, the name `leadership_sponsors.csv` gives; NULL when neither has one |
| `sponsor_candidate_id` | §7.4 | NULL when the rule and the list give none |
| `sponsor_source` | | `rule` or `list`; NULL with no sponsor id |

A committee `cm` designates `D` that the file lacks has no row: it is a leadership PAC (§7.2) with no sponsor.

**`lobbyist_pac`**: key `(cycle, committee_id)`, one row per committee rule b flags in the cycle and the cycle's `committee` holds (2024: 1,459, Q7f). Measured by NEU-2175 on a hand transform of 2024 on the VM (build `20261126T011839Z`, FEC's files of 2026-11-25): **1,461 rows**, Q7f's 1,459 and the two committees whose same-day Form 1s disagree (§7.2), each flagged by its higher, ticked image number where the measurement's file order left it unflagged.

| Column | From |
|---|---|
| `committee_id` | `Committee_Id` |
| `filed_date` | The deciding Form 1's `Date_Filed` |
| `image_num` | The deciding Form 1's image number in `Link_Image` |

**Checks** (NEU-2175): each key unique; every `committee_id` in the cycle's `committee`; `sponsor_source` `rule` or `list`, set exactly when `sponsor_candidate_id` is; an id the rule gave a candidate of the cycle and no alias. A cycle's transform holds no other cycle's candidates, so a list id is not checked against them there: `tests/unit/test_transform_leadership_lobbyist.py` holds the list to one row per cycle and committee, each naming a well-formed candidate id, and §7.7's gold checks, which see every cycle, hold the id to a candidate fundlens holds.

Rejected: the user chose separate tables over `sponsor_name` and `sponsor_candidate_id` columns on `committee` (no join, no backfill-pending table), at the cost of one more public table; the ticket's long `committee_attribute` (mixed types in one column, a pivot on every read). `lobbyist_pac` follows `leadership_pac` for the same reason (**checkpoint**): `committee` stays v1's.

### 7.4 The sponsor

1. **The name rule** (**checkpoint**; Decision 3). A `Sponsor_Name` is matched to the cycle's silver `candidate`, each resolved through `alias_of`, on last name and first given name, compared as `03_candidate_committee_link.sql`'s alias rule and `04_contribution.sql`'s self-funding test compare them (`HOVDE, ERIC D` is `HOVDE, ERIC`). A name matching one person takes that person's id, the one `alias_of` points to when the match is an alias. A sponsor name with no first given name (nothing after the comma) matches nobody. A name matching several people, or one name under several ids, or no candidate, takes none.
   - 2024: 545 named sponsors; 460 match one person, 41 one name under several ids, 15 several people, 29 none (Q4d). Rung 1, the whole normalized name, takes 96 fewer ids (405 against 501) and is rejected (Q4e, Q5c).
   - **The check.** OpenFEC's `sponsor_candidate_ids` (from each PAC's Form 1) was the measurement's check and is never a pipeline source: it is no bulk file (§2, files read) and would put an API key and rate limits in the weekly run. By id it agrees with the rule at 99.19% in 2024 and 92.8–98.7% in other cycles (Q12b), because it gives a sponsor's current id: Schiff's Senate id on his House-era PAC. Read by person across 2010–2026, a name matching one person is confirmed in 2,649 of 2,721 checked cases, names the same person under another office's id in 49, and in 23 differs, each one OpenFEC's error or one person's older id (Q14). The 99% bar, set on 2024 and every profiled cycle, was missed by id; the checkpoint scored it by person, across 2010–2026.
   - **Several ids.** A name matching one name under several ids is where taking the one standing in a race goes wrong: it picks Dan Sullivan of Massachusetts for the Alaska senator's PAC, Michael Simpson of South Carolina for Idaho's, John Conyers III for John Conyers Jr.'s (Q14b). So such a name takes no id from the rule. Rejected: the in-race pick as tested, whose errors are found only by reading every one.
2. **`src/fundlens/fec/leadership_sponsors.csv`** (Q16; Decisions 4 and 5): `cycle, committee_id, sponsor_name, candidate_id, source`, key `(cycle, committee_id)`, 2,582 rows for 2010–2026, committed by NEU-2173. A row overrides the rule for its committee and cycle. It has a row where the file leaves the sponsor blank (2,041), where the name matches no candidate (255), and where it matches several ids (286), each when OpenFEC names one person and fundlens holds a candidate under the id the row takes: among OpenFEC's ids (and, for several ids, the matched ones), the one standing in a race of the cycle, then a candidate of the cycle, then the lowest held. `source` cites the committee's FEC page. A case gets no row when OpenFEC names nobody (532 blanks, 42 others), several people (6), or an id outside the matched ones (4). `candidate_id` may be any id fundlens holds a candidate under in some cycle, so a retired member's PAC links to their page.
3. **Blank sponsors are filled** (**checkpoint**; Decision 4). The file leaves 206 to 341 sponsors a cycle blank, and OpenFEC names one for 73–86% of them (Q12b): in 2024, 242 of 288, $198.8M of their $208.6M in file receipts, among them Save America (Trump), Jobs, Freedom and Security PAC (Cruz), Heartland Values (Thune), MC PAC (McCarthy), Eye of the Tiger (Scalise) and Bluegrass (McConnell) (Q5f–g). No bulk field names them: `cm`'s connected organization holds a fundraising committee's name (Q15). Rejected: the spec's pinned rule that a list row never names a sponsor the file leaves blank, which leaves the largest leadership PACs unlinked; filling only active members' PACs, a line that is ours and not FEC's.
4. **Keeping the list.** A new leadership PAC whose sponsor the rule cannot link (blank, unmatched or several ids) has no link until a row is added; the transform logs the cycle's leadership PACs, how many the rule links, how many the list links and how many have none, so the current cycle's gap is seen in each run's log. A row is added from the committee's FEC page, which shows the Form 1's sponsor. Asserted, not measured: that a PAC's sponsor today, as OpenFEC gives it, was its sponsor in each earlier cycle the list covers; a leadership PAC rarely changes sponsor, and none in the measurement visibly did.

### 7.5 Silver `bundling_report`

`sql/silver/16_bundling_report.sql` (NEU-2175). Key `(cycle, source_record_id)`, one row per Form 3L report in `lobbyist_bundle.csv` whose recipient is a committee of its cycle, amendments included (the user's choice over one row per committee and half-year, which hides the reports behind a figure; and over the tickets' `bundled_contribution`, which reads as one row per gift). 2024: 317 rows, 316 by coverage end (Q8a) and one with none (Q8f).

| Column | From | Notes |
|---|---|---|
| `source_record_id` | `Link_Image` | The image number, as text: the digits after `?_` (or `?`) in the URL, 11 digits on 637 rows and 18 on 1,292. Unique in the file (read 2026-11-25) |
| `committee_id` | `Committee_Id` | The recipient |
| `report_type` | `Report_Type` | As filed (34 strings, several for one report: Q1g) |
| `receipt_date` | `Receipt_Date` | |
| `coverage_start`, `coverage_end` | `Coverage_Start_Date`, `Coverage_End_Date` | `coverage_start` NULL on 29 rows, `coverage_end` on 14 of them (Q8a, Q8f) |
| `half_year` | `coverage_end` | `<yyyy>-1` (January–June) or `<yyyy>-2`; NULL with no coverage end |
| `period_amount` | `Quarterly_Contribution` | As filed: the covered period's amount, which monthly filers fill too |
| `semi_annual_amount` | `Semi_Annual_Contribution` | As filed |
| `is_superseded` | | The amendment rule below |
| `amount` | | What the row adds to the bundled total (§7.6). Sum this, never the two filed amounts |

- **A report's cycle** is its coverage end's year, rounded up to even; with no coverage end, its receipt date's (**checkpoint**; Decision 9). A report with no coverage end has `amount` 0: it falls in no half-year. 14 rows, $34,000 in period amounts and $224,684 semi-annual across 2010–2026 (Q8a, Q8f). A report with an end and no start (15 rows, $22,500 in period amounts and $304,440 semi-annual) counts in its end's half like any other, is never superseded, and holds no other report: Q10's figures count it so. Rejected: dropping blank-coverage reports, which loses filed reports for no gain.
- **A report whose recipient is no committee of its cycle is dropped** (**checkpoint**), as an outside-spending spender `cm` lacks is (§6.1): 5 committees, five $0 reports under hoax-like names (Q8e). Rejected: keeping them, with no recipient check.
- **Amendments** (Decision 7). Among a committee's reports with the same coverage start and end, the one with the latest `Receipt_Date`, then the higher image number, is kept; the rest are superseded, `amount` 0. 87 keys on 194 rows; 107 superseded ($51.8M period, $32.4M semi-annual); 4 keys tie on receipt date and are decided by image number (Q9a–c). A report with a blank coverage date is never superseded. Reports are amended late (DCCC's June 2024 report on 2026-10-23; 211 kept reports received after their cycle ended, Q9g), so a re-extract can change a past cycle's total.
- **Checks** (NEU-2175): the key is unique; every recipient is in its cycle's `committee`; per committee and half-year, `amount` sums to §7.6's figure, worked out again from the file (`silver_bundling_report_total.sql`); a superseded row's `amount` is 0, and so is a row's with no coverage end.
- **Over the whole file.** Kept-ness, which report holds another and the half-year figure are read over every cycle's reports, as Q9 and Q10 read them, so a report spanning two cycles holds the reports inside it, and only then are the cycle's rows kept.

### 7.6 The bundled total

Per committee and half-year, from its kept reports (**checkpoint**; Decision 8):

- the **half-year figure**: the semi-annual amount on the kept report with the latest coverage end in the half that carries one above $0; between two such reports with the same end, the one with the later coverage start, then the higher image number (one case, C00003418's second half of 2011, where both carry $191,600);
- the **innermost period amounts**: the period amounts added, of the kept reports whose covered period holds no other kept report of the committee;
- the half-year's bundled total is the greater of the two. A cycle's is its four halves added.

Form 3L asks for both because a lobbyist may cross its reporting threshold over a quarter or only over six months, so the two never add (`CONTEXT.md`, Bundling report). Kept reports nest: a six-month year-end report whose period amount equals its semi-annual figure sits beside the half's quarterly reports, holding 9.16% of the file's period dollars, over the 1% bar (Q9e). Read innermost, the halves whose semi-annual figure falls below the periods' sum drop from 55 ($13,582,066) to 8 ($267,586) (Q10c). Rejected: every kept report's period amounts, as the spec pinned, which counts the nested reports twice (2020: $47,029,810 against $36,828,085).

`amount` is placed so it sums to this: a kept report adds its period amount unless it holds another kept report of its committee; the kept report carrying the half-year figure also adds what that figure exceeds the half's innermost period amounts by; every other row adds 0.

| Cycle | Recipients | Bundled total | Half-year figures | Innermost period amounts |
|---|---|---|---|---|
| 2010 | 92 | $16,737,764 | $15,870,959 | $13,260,312 |
| 2012 | 65 | $27,498,866 | $26,928,591 | $23,504,718 |
| 2014 | 38 | $10,100,286 | $10,052,699 | $8,070,125 |
| 2016 | 45 | $38,431,722 | $37,790,080 | $36,669,565 |
| 2018 | 45 | $11,110,339 | $10,815,427 | $9,605,161 |
| 2020 | 62 | $36,828,085 | $36,179,596 | $34,622,276 |
| 2022 | 58 | $16,770,812 | $16,716,577 | $14,809,524 |
| 2024 | 84 | **$57,262,231** | $56,544,915 | $52,156,278 |
| 2026 | 88 | $52,879,635 | $48,715,087 | $48,141,602 |

(Q10a; FEC's file of 2026-11-25.) NEU-2175's definition of done is within 1% of 2024's. Measured by NEU-2175 on a hand transform of 2024 on the VM (build `20261126T011839Z`, FEC's files of 2026-11-25): **317 `bundling_report` rows, 6 superseded, bundled total $57,262,231.23 at 84 recipients**, Q10a's figures exactly. So C00839324's report with no coverage end, 2024's by its receipt date, is a 2024 committee's, and none of Q8e's five dropped recipients is 2024's. DuckDB held 20.12 GiB after `13_electioneering_communication.sql` and 20.13 GiB after `16_bundling_report.sql`, peak resident 23.04 GiB across the three models, so they cost about 0.01 GiB and `docs/capacity.md` has no entry for them. Every 2024 recipient's total is within its counted individual contributions, $57.3M against $2.55B (Q11), as the shared contract assumes. Recipients, counted per cycle across 2010–2026, are mostly campaigns (318), party committees (7, $118.4M of period amounts), joint fundraising committees (23, $109.5M) and leadership PACs (27, $632,030); the rest are other PACs, nearly all $0 (Q8d). The total cannot show who bundled, for whom, or which gifts.

### 7.7 Gold

Adds to v1 §7.1 and to §6.5 above; built by NEU-2176. Gold's `committee` and `candidate` are one row across cycles, and every fact here is per cycle, so each lives on `committee_cycle` (**checkpoint**). Rejected: a separate gold `leadership_pac` table, a join the pages need for one link; the latest cycle's values on `committee`, which shows only the last sponsor of a PAC whose sponsor changed.

| Field on `committee_cycle` | Definition |
|---|---|
| `is_leadership_pac` | §7.2: designation `D`, or a `leadership_pac` row |
| `is_lobbyist_pac` | A `lobbyist_pac` row |
| `sponsor_candidate_id`, `sponsor_name` | The `leadership_pac` row's; NULL without one |
| `bundled_total` | The cycle's `bundling_report.amount` at the committee; 0 where there is no report and the cycle has the table (2010–), NULL before 2010 or where the build lacks it (§2, older builds) |

- **Which builds hold the table.** "No rows" (§2) cannot tell a build lacking `bundling_report` from a committee with no report, so `load` registers `silver_held`, each silver table each cycle's build holds, and `bundled_total` is the one gold figure that reads it (NEU-2176). Every other figure reads a missing table as no rows, as §2 has it.

- **A candidate's leadership PACs** are the `committee_cycle` rows whose `sponsor_candidate_id` is the candidate or a candidate id redirecting to them (v1 §7.1's redirect), across every cycle. A page shows the selected cycle's values.
- **No new search entity**: a leadership PAC is a committee and already searchable by name.
- `bundled_total` is in no receipt total, no `cycle.total_amount`, no donor figure and no top list. A leadership PAC's money is credited to no candidate, its sponsor included; the six committees the `linked` rule credits are each the committee `cn` names principal, raising as a campaign (Never Surrender, $495.9M of 2024, Trump's; Q6).
- **Checks** (gold): `bundled_total` equals its silver sum; a committee with a sponsor is a leadership PAC; every `sponsor_candidate_id` is a candidate fundlens holds in some cycle (§7.3: silver cannot check a list id against another cycle); no receipt total moves on the fixture.
- **The API and pages** (NEU-2177, NEU-2178) read these fields: a candidate page links its leadership PACs; a committee page shows the flags, the sponsor and the bundled total, labelled as already counted in individual contributions. Listing a committee's bundling reports is not planned: the public dataset has them.

**Checked against FEC.** Measured by NEU-2179 on 2024's first published build with §7's tables (`20261126T191724Z`, [leadership-bundling-run.md](../runbooks/leadership-bundling-run.md) Log): the ten sponsors as Q13a has them, each linked by the rule, and the list's Scalise for Eye of the Tiger, each with a candidate page that lists its PAC; the five bundled totals within $1 of Q13b, its whole dollars, and 2024's $57,262,231.23 equal to Q10a; no receipt total moved. Jayapal's and Cornyn's pages each list a second 2024 leadership PAC, Build Our Movement PAC and R Senate PAC, both OpenFEC's leadership PACs with that sponsor.

### 7.8 What each cycle range has

| | 2010–2026 | 1980–2008 |
|---|---|---|
| Leadership PAC flag | designation `D` or the file | designation `D` |
| Sponsor | the rule and the list | none: no file |
| Lobbyist/registrant flag | `lobbyist.csv`, rule b | none |
| Bundling reports, bundled total | yes | none: NULL |

No cycle 2010–2026 needs a rule of its own: every leadership file's header equals 2024's and none has a committee on two rows (Q12a). Rung 2 matches 82–94% of named sponsors to a candidate, rising with the cycle (Q12a); a few of those match several ids and are the list's (41 in 2024, Q4d). The rule itself, one person only, links 77.8% (2010), 76.9%, 79.3%, 82.5%, 84.9%, 82.9%, 84.4%, 84.4% (2024) and 85.2% (2026): 168 to 548 sponsors, 2,861 in all, derived from Q12a and Q16a (rung 2's ids less the several-id names) and equal to Q4d for 2024 and Q14e in all.

### 7.9 Dataset and older builds

- `leadership_pac`, `lobbyist_pac` and `bundling_report` join the public dataset (§8) and `paths.BACKFILL_PENDING` in NEU-2175's PR. `bundling_report`'s README entry says: sum `amount`, never `period_amount` or `semi_annual_amount`; amounts are never to be added to `contribution` amounts, since every bundled gift is already a contribution; no row names a bundler or a donor.
- A live build transformed before NEU-2175 has none of the three, and reads as having no rows until NEU-2180's backfill (§2).

## 8. Public dataset

Adds to v1 §9, whose layout, manifest and license stand.

- Every silver table this project adds joins the dataset under `v1/`, as an additive change: a new table directory, a `CHANGELOG.md` entry, no `v2/`.
- The milestone's **spec ticket** (NEU-2141, NEU-2150, NEU-2163, NEU-2173) adds the table to v1 §9's table list.
- The **silver ticket** that builds the table adds it to the dataset in the same PR: `DATASET_TABLES` in `publish/dataset.py`, its column descriptions in `docs/dataset/columns.yaml`, `schema/<table>.json` by `task dataset:schema`, a `docs/dataset/CHANGELOG.md` entry, the README where it lists tables, and `paths.BACKFILL_PENDING`. `tests/integration/test_dataset.py` already fails on a missing description or a stale schema. So a table is public from its first build. Rejected: the milestone's runbook ticket or one ticket at the project's end, both of which leave built tables unpublished for weeks.
- Until NEU-2180's backfill, a snapshot's manifest lists a new table with only the cycles whose live build has it (§2, older builds).
- A table that is context and in no total (M4's `bundling_report`) is still published; its README entry says what it must not be added to.

## 9. Raw filings (M5)

A **raw filing** (`CONTEXT.md`) is one report as its committee or spender filed it, before FEC turns it into rows of its bulk files. NEU-2181 measured what they hold and what reading them costs (`docs/spikes/raw-electronic-filings.md`, 2026-12-17), and the checkpoint of that day decided the rest. ADR-0018 records the decisions.

| Area | Decision | Rejected |
|---|---|---|
| Source | FEC's daily electronic-filing archive, from its public bucket by key, beside the bulk files. Bronze keeps each day zip as downloaded; a day whose size or `Last-Modified` changes is downloaded again, since FEC adds filings to past days (Q1j: 1,059 filings on 141 late-rewritten window days). | Fetching each filing from docquery (about 380,000 requests for the window); FEC's API (60 calls an hour). |
| Parser | fundlens's own reader: DuckDB over each file's records, a record type to columns by FEC's vendored column list for the file's version, dollar fields found by name, non-UTF-8 lines reread as Latin-1, a pair of double quotes wrapping a field taken off (NEU-3311). It equals `fastfec` on every record type's rows and dollars (Q2c). | `fastfec`: a dependency, 8× slower here, and a new format waits on its maintainers. `fecfile`: early testing, and it double-counts a filing. |
| Which filing counts | R1: the latest filing of each amendment chain, the chain followed through the header's `FEC-<number>`, and a paper filing joined by committee and coverage end. 13,432 of 13,673 committees within 1% of `INDV_ITEM_CONTB` (Q6a). No earlier filing of a chain counts (`CONTEXT.md`: Amendment chain), and where two chains of one committee share a coverage end, only the later one counts (Q6h). | The latest electronic filing of each chain (13,391: counts an original a paper amendment replaced); the latest filing per coverage end (counts superseded filings, as FEC's figure does); the latest with itemized rows; the filings the bulk files name (misses the DSCC's June 2024). |
| Where both hold a row | The bulk row stays and the raw filing corrects it: its filed amount with cents, its filed line, its memo parent. A counted filing's Schedule A row no bulk row has by (`FILE_NUM`, `TRAN_ID`) is added, marked as from a raw filing. (`FILE_NUM`, `TRAN_ID`) is unique in the raw filings (Q4a). `TRAN_ID` is compared in capitals (NEU-3265): the bulk files write every one in capitals and the raw filing keeps its filer's (`SA11Ai-CN20331`, `11ai-000650225`), so compared as written a whole filing never matched and each of its rows was counted twice, 213,496 rows ($21.8M) of 2024's at 199 committees. | Replacing the bulk files with the raw filings: the bulk files carry FEC's own keying of paper reports, which the raw filings lack before 2019. |
| What is read | Schedule A (the missing rows and reports, cents, the filed line, the memo parent), Schedules C and D (loans and debts, at their latest balance), and Form 3L's `SA3L` bundlers. | Form 5's contributors: 98.5% are in `indiv` already (Q5). Form 9's: 13 rows in 2024. Schedules H and L, Form 6 and the summary pages: no question a page asks. |
| Paper | Paper filings since 2019 that the bulk files name and bronze lacks, by file number from `docquery.fec.gov/paper/posted/`, into `bronze/paper/<file number>/`. Read by FEC's paper formats (P1.0–P3.4, vendored beside the electronic lists), the dollar fields found by name; only the cover and the census are kept, no Schedule A, C or D row (a paper line has no transaction id of the bulk files'). A paper Form 3, 3X or 3P joins the chain of its committee's electronic report with the same coverage end, so R1 counts it if it is the latest. | FEC's paper archive (§3.2). |
| Cycles | The 2023-on window first, which the weekly run keeps current (about a minute a week). Then 2008–2022 by hand, once `docs/capacity.md` clears the box's disk (Q11 expected about 19 GB more parsed Parquet on it; the reader puts that Parquet in R2, so the box needs one day unzipped at a time: `docs/capacity.md` → *Raw-filing backfill*, NEU-3158). Its 57 GB of day zips go to R2, not the box (ADR-0002). The 2008 cycle's raw filings begin on 2007-01-01, in format 5.3, which is comma-separated; 2008 to 2011 are 5.x, 6.x and 7.0, whose lists are vendored since NEU-3158 (the reader reads a format before 6 for its cover and census only, formats 6 and 7 for Schedule A too, and Schedules C and D and `SA3L` from 8.0, by position). | 2002–2006: formats before 5.0 have no vendored list, and format 2.02's header is a `/* Header` block the reader does not read. |

The tickets, each blocked by the one before it in this list or by NEU-3153:

1. NEU-3152 catalogues and extracts the archive.
2. NEU-3153 reads it in transform, and writes silver `raw_filing` with R1's `counted` flag.
3. NEU-2206 recovers the missing rows, reports and cents (built: v1 spec §4, `sql/raw_receipt.sql`); NEU-2404 puts the filed line on `contribution` and `organization_receipt` (built: `fec.lines.placed_line`, `sql/raw_receipt.sql`); NEU-2275 resolves the memo parent (built: `raw_memo_parent` in `sql/raw_receipt.sql`, read by the orphaned-attribution rule in `sql/silver/04_contribution.sql`: a memo line the rule would count is dropped when its raw parent is a memo line, a row the bulk files hold or a row the recovery adds (NEU-3285: a parent counted beside its attributions counted the gift twice, Fairshake's $14,000,000 of 2024); the rule alone stays for a line with no raw parent named, or whose parent the recovery does not add).
4. NEU-3154 (loans), NEU-3155 (debts) and NEU-3156 (bundlers) add a silver table each, with its page; each joins the dataset as §8 says. Loans are built (NEU-3154): silver `loan` (`sql/silver/17_loan.sql`) is one row per loan per cycle, keyed as Q5b keys it (committee, lender, date incurred, original amount), from the counted filings' `SC`, `SC1` and `SC2` records, the loans the committee made left out (`SC/9`, or `SC/11` on a Form 3P: owed to it, not by it; NEU-3336), with the balance of the latest counted report that lists it (the later coverage end, then the higher filing number). Gold `committee_loan` carries each committee's loans, and each loan's candidate through the `credited` rule, to the committee page and the candidate page (the candidate's own loans marked `is_candidate_loan`). A loan is in no receipt total. A build without raw filings has no `loan` rows (`paths.BACKFILL_PENDING`). Debts are built (NEU-3155): silver `debt` (`sql/silver/18_debt.sql`) is one row per debt per cycle, keyed as Q5e keys it (committee, creditor, purpose), from the counted filings' `SD` records, the debts owed to the committee left out (`SD9`, or `SD11`; NEU-3336), with the balance of the latest counted report that lists it (the later coverage end, then the higher filing number): every line that report gives the debt, summed, the other columns from the line with the lowest transaction id (NEU-3338; Q5e kept one line). Gold `committee_debt` carries each committee's debts, the largest balance first, to the committee page; the candidate page lists none. A debt is shown as filed and is in no total fundlens computes: one filer's implausible debts to its own candidate (C00840389's, where filed as owed by it) are rows like any other. A build without raw filings has no `debt` rows (`paths.BACKFILL_PENDING`). Bundlers are built (NEU-3156): silver `bundler` (`sql/silver/19_bundler.sql`) is one row per `SA3L` line of the counted Form 3L filings, read with Schedule A's columns: the bundler's name, address, employer and occupation, the bundled amount and the report's coverage. Unlike a loan or a debt, a report restates no bundler, so no row is collapsed, and a bundler on two reports has two rows. Gold `committee_bundler` carries each committee's bundlers, the largest amount first, and each row's candidate through the `credited` rule, to the candidate page (the committee page lists none: §7.7's `bundled_total` is its figure). A bundled amount is already counted as the individuals' gifts and is in no total, and no `SA3L` line reaches `contribution` (`sql/raw_receipt.sql` recovers itemized lines 11(a)(i) and 17(a) only). A bundler is not linked to `lobbyist_pac` or a resolved donor. A build without raw filings has no `bundler` rows (`paths.BACKFILL_PENDING`).
5. Paper filings since 2019 are built (NEU-3157): `fundlens extract-paper` (run by `extract` once the cycle's files are in, before its marker) takes the `FILE_NUM`s of the cycle's `indiv`, `oth`, `pas2` and `oppexp` that follow the archive's first filing and are in no parsed day, and fetches each not already in `bronze/paper/` from docquery (`fec.paper`, `transform.paper`); transform reads them together as one more "day", `paper`, of `electronic_filing` (`fec.raw_filings.ensure_paper_parsed`, `parsed/paper/<date>/`), and silver `raw_filing` joins a paper Form 3, 3X or 3P to the chain of its committee's electronic report with the same coverage end. A paper filing is read for its cover and census only, so a report amended on paper counts the paper filing and reads no loan, debt or bundler of it: the original's, in a chain it no longer counts, are no longer read either. NEU-3158 backfills 2008–2022.

Format 8.5, which FEC has filed in since 2025-09-02, has no column lists in `eFilingFormats.zip`. Its money records have 8.4's field counts, and 8.4's lists read them with no dollar field failing (Q3); NEU-3153 found FEC has published no 8.5 lists (its 8.5 changes are to Forms 1/1S and 99), so a file in 8.5 is read with 8.4's (`raw_filings.UNPUBLISHED_FORMATS`), and a test holds that 8.5's money records keep 8.4's field counts.

## 10. Milestones (outline; detail in Linear)

1. **M1 Reported totals** — the project spec, CSV extraction, `weball`, `webk` and `committee_summary`, silver `reported_total`, coverage and reconciliation, gift-size buckets, the older-builds list (NEU-2352).
2. **M2 Spending** — `oppexp`, silver `operating_expenditure`, spending categories, committee and race spending, the itemized spending list, payee pages.
3. **M3 All outside spending** — the 24/48-hour file, electioneering communications, communication costs and party coordinated expenditures, by kind on race and candidate pages.
4. **M4 Leadership PACs and lobbyist bundling** — `leadership`, `lobbyist` and `lobbyist_bundle`; then the backfill of every new table for every cycle.
5. **M5 Raw electronic filings** — NEU-2181's spike, then the archive into bronze, the reader and `raw_filing`, the bulk files' missing rows, reports and cents, the filed line, the memo parent, loans, debts, Form 3L's bundlers, paper filings since 2019, and the 2008–2022 backfill (§9).
