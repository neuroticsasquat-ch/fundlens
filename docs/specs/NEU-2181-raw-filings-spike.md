# NEU-2181 — Spike: should fundlens ingest FEC's raw filings, and how?

**Ticket:** [NEU-2181](https://linear.app/neuroticsasquatch/issue/NEU-2181) · **Project:** P-NEU-107 "fundlens: every FEC dollar" · **Milestone:** M5 Raw electronic filings (spike)
**Project spec:** `fundlens-every-fec-dollar-project-spec.md` §9 (a stub this ticket fills), §3.2 (the two archive rows), §4.5 (reconciliation), §6.4 (electioneering amendments) · **Glossary:** `CONTEXT.md` (**Raw filing** and **Filed line**, added at planning) · **ADRs:** 0001 (one machine), 0002 (R2 is the store of record), 0004 (earmarks count once)
**Blocked by:** nothing. **Blocks:** NEU-2206, NEU-2404, NEU-2275. **Related:** NEU-2163 (left Form 5 and Form 9 donors, and electioneering amendments, to this ticket).

Planned 2026-12-17. `/implementit NEU-2181` produces **one PR** in two stages with a **checkpoint** between them (§6). First comes `docs/spikes/raw-electronic-filings.md`, measured on the Mac with one timing on the production box. Then, once the user has settled what the measurement leaves open, come project spec §9, an ADR and the Linear tickets. No production ingestion code: nothing under `src/`, `sql/`, `frontend/` or `tests/` changes.

## 1. What and why

Some money facts may exist only in raw filings: loans and debts in detail, the donors behind Form 5 spenders and Form 9 electioneering sponsors, and Form 3L's named bundlers. The bulk files also omit rows and whole reports, drop cents, and drop two facts fundlens now infers: each row's filed line and each memo line's parent. Three tickets wait on whether raw filings become a source. This spike measures what they hold, what reading them costs and which filing of a period counts, and ends in a yes or no per schedule.

### 1.1 Decisions pinned (grilled 2026-12-17)

| Decision | Pinned | Why (rejected alternative) |
|---|---|---|
| Extent | **All of 2024, once.** Every raw filing of the 2024 cycle is parsed, and one join to the bulk rows answers NEU-2206's gaps, NEU-2404's filed-line differences and NEU-2275's memo parents, for every committee. NEU-2206 and NEU-2404 lose their measuring steps. | The three tickets need the same join. Rejected: the gaps only (the later tickets repeat the download and parse); a sample (gaps are lumpy: at the six national parties two missing reports hold $10.7M, against $7.6M over 107,565 missing rows, and NEU-2206 would still have to measure everything). |
| Where it runs | **On the Mac, in this worktree's `app` container, plus one timing on the box.** Claude runs everything but that timing: the adopted parser on the race week, in production's worker, by the user. | Every input is public. Rejected: production's worker for all of it (hours of hand steps; deploys are refused while a hand command runs; the Sunday 03:00 UTC run); the Mac only (the box's cost would be an estimate). |
| Parsers | **Three: `fastfec`, `fecfile`, and fundlens's own reader**, which splits records by type and reads them in DuckDB with column lists vendored from FEC's format files. | Every other FEC file is read that way, and Q9, Q14 and Q15 of `docs/measurements/summary-files-2024.md` already read `.fec` files as delimited text. If it matches, the image gains no dependency. Rejected: the two named parsers only; dropping `fecfile` untimed. |
| Which filing counts | **Candidate rules scored against FEC's itemized figure** over every 2024 committee (Q6). The best scorer is proposed at the checkpoint, with the list of where it still loses. | Rejected: FEC's API most-recent flag as the rule (in no bulk file, so the pipeline would depend on a rate-limited API; it is a cross-check here); fixing the rule from the two known party cases. |
| What is looked for | **A census of every form and schedule**, then detailed profiles of the ticket's named schedules only. | The parse touches every record anyway, and "every FEC dollar" gets checked against the filings. Rejected: the named schedules alone; Form 13 (inaugural donations) as a sixth profile (it belongs to no race). |
| Paper filings | **A census of the whole paper archive** (0.62 GB), by cycle. No row-level join. | Its records carry no transaction id. Rejected: 2024 only (almost no paper is left by then, so it says nothing about the Senate years that raised the question); ruling it out unmeasured (project spec §9 asks for the measurement). |
| Worth ingesting | **A page question it answers.** Yes when the schedule answers a question that a race, candidate, committee or donor page cannot answer today, and 2024 has enough named rows to do it. Dollars set the order, not the yes. | Rejected: a dollar floor (it drops Form 3L's bundlers, who matter for their names); everything readable (each schedule still costs silver, checks, gold, an API and pages). |
| Outcome | **A checkpoint, then everything in the same PR:** the document, §9, the ADR and the accepted tickets. | NEU-2206 then starts at the code. Rejected: leaving the ADR to NEU-2206 (the rule would be decided here and recorded elsewhere later); the document and a proposed list only. |

Defaults confirmed in one question:

- **Loans and debts are counted once, at their latest balance.** A report lists an unpaid loan again every period, so adding rows multiplies it.
- **FEC's API is a check on coverage, never a pipeline source** if the archive is read anyway. The user supplies an api.data.gov key.
- **Older years:** one busy filing day per cycle from 2002, through the adopted parser.
- **The document** is `docs/spikes/raw-electronic-filings.md`, with every query inline and dated, as in `docs/measurements/`.
- **No day-count timebox.** If a step runs long, cut in this order: older years (Q10), paper (Q9), `fecfile` beyond one day of the race week, Form 3L's profile. A cut is named in the document.

Set by this spec, not asked: a step "runs long" when its first day's rate projects it past four hours.

## 2. What was read at planning (2026-12-17)

From a listing of FEC's bucket, HTTP headers, the parsers' package pages and FEC's API description. No filing was opened.

| | |
|---|---|
| Where | `https://www.fec.gov/files/bulk-downloads/electronic/<yyyymmdd>.zip` and `…/paper/<yyyymmdd>.zip` (a day with no paper is `<yyyymmdd>.nofiles.zip`, 1 byte). Each answers 302 to a public S3 bucket, `cg-519a459a-0ea3-42c2-b7bc-fa1143481f74.s3-us-gov-west-1.amazonaws.com`, which **allows anonymous listing** (`?list-type=2&prefix=bulk-downloads/electronic/`) with key, size and `Last-Modified` |
| Electronic | 9,331 objects, 98.24 GB zipped. `19970620-20010201.zip`, `20010201-20010403.zip`, then a zip per day to 2026-12-16. Three days also have a `_2.zip` |
| By filing year | 2023 2.37 GB, 2024 14.82, 2025 5.49, 2026 16.34; 2022 11.34, 2021 10.43, 2020 16.69. The archive days 2023-01-01 to today hold 39.0 GB |
| Largest days | `20221215` 2.98 GB, `20260131` 2.79, `20201204` 2.14, `20240131` 2.06, `20241016` 1.66 |
| Rewrites | **508 of the 3,272 daily zips since 2018 (55.9 GB) were modified more than three days after their date**, 56 of them in December 2026. A day's zip is not final |
| Paper | 7,942 objects, 0.62 GB: 27–69 MB a year over 2006–2018 (2007's is 21), about 1 MB or less a year since |
| Formats | `eFilingFormats.zip` (12.7 MB) and `PaperFormats.zip` (3.3 MB), beside the archives |
| `fastfec` | 0.4.1, 2025-09-15, MIT, wheels for manylinux x86_64 and aarch64. Repository last pushed 2026-04 |
| `fecfile` | 0.9.1, 2025-05-03, Apache-2.0, pure Python. Its README says it is in early testing and not to be trusted on all filings |
| FEC's API | Endpoints exist for Schedule C (`/schedules/schedule_c/`), Schedule D (`/schedules/schedule_d/`) and Form 5 contributors (`/schedules/schedule_a_form5/`). None was seen for Form 3L's bundlers |
| The Mac | 212 GB free; Docker has 14 CPUs and 18.8 GB of memory |

**The ticket says no bulk file holds its target schedules. The code says otherwise for some.** `indiv` carries type `19`, which `fec_line` places as `electioneering` (a Form 9 donation, `CONTEXT.md`'s Other-lines money), and the loan receipts `16C` to `16R`. So each target is checked against `indiv` and `oth` before it is called missing (Q5).

**Asserted, not measured**, each checked by the query named:

- Record types: `SC`, `SC1` and `SC2` for loans, `SD` for debts, `F56` for Form 5 contributors, `F92` for Form 9 contributors, `SA3L` for Form 3L's bundlers (Q3).
- That a raw filing's number is the bulk row's `FILE_NUM`, and that (`FILE_NUM`, `TRAN_ID`) is unique among a filing's Schedule A rows beyond the 142 filings Q9 checked (Q4).
- That the daily archive holds every electronic filing `docquery.fec.gov/dcdev/posted/` serves, amendments included (Q1).
- That unzipped 2024 fits a day-at-a-time run on the Mac (Q2 projects it).

## 3. Definitions

- **Raw filing, filed line, superseded filing, memo line's parent, conduit, itemized total:** `CONTEXT.md`'s.
- **A 2024-cycle filing:** its coverage end date is in 2023 or 2024. One with no coverage dates (Form 5 and Form 9 notices among them) goes by its rows' dates, else its filing date.
- **Archive window:** days 2023-01-01 to the run's day, so year-end reports and late amendments are in. A filing found in two zips is read once, by its number.
- **The race week:** 2024-07-15 to 2024-07-21, 1.67 GB zipped: July quarterly and monthly reports.
- **The itemized line:** 11(a)(i) on Forms 3 and 3X, 17(a)(i) on Form 3P, the line `INDV_ITEM_CONTB` totals.
- **Missing row:** a Schedule A row of a counted filing, on the itemized line, whose (`FILE_NUM`, `TRAN_ID`) is in neither `indiv` nor `oth`. **Missing report:** a counted filing with such rows and none in bulk.
- **Dollars** leave memo lines out unless a figure says otherwise. Amounts cast with failures counted.
- **Conduits** (ActBlue, WinRed and any other `CONTEXT.md` **Conduit**) are a line of their own in every gap figure, outside the headline: fundlens counts an earmark at its recipient (ADR-0004), and their filings are most of the volume.

## 4. The run

### 4.1 Setup

- The worktree's own compose stack, `app` container. Check free space inside the container first, and hold at least 40 GB back.
- **Downloads**, all from FEC, all public: the archive window (39 GB, one day at a time, each zip deleted once parsed); the paper archive (0.62 GB); the two format zips; `indiv24.zip` (about 4.2 GB), `oth24.zip`, `cm24.zip` and `committee_summary_2024.csv`; one day per older cycle (Q10). `fastfec` and `fecfile` come from PyPI into a throwaway environment, never into `pyproject.toml`. Every zip is data: nothing in one is executed.
- **What is kept per filing:** a row per filing (number, form, version, committee, report type, amendment marker, the filing it amends, coverage dates, received date, its summary's itemized line), a count and sum per record type, and Parquet of the Schedule A fields the joins need (number, filed line, `TRAN_ID`, `BACK_REF_TRAN_ID`, entity, name, date, amount, memo code and text) and of every target schedule in full.
- **The API key** is read from `FEC_API_KEY` in the shell, sent in the `X-Api-Key` header, and never written to a script, the document, a URL or a commit. `DEMO_KEY` served 10 calls an hour in November.
- The work directory is deleted at the end, and the document says so.

### 4.2 Questions

Each is one or more dated blocks with their output and a sentence or two of reading.

**Q1 — The archive.** The listing restated by script: objects, bytes, first and last day, by year, for electronic and paper. Rewritten days by how late. What a rewritten day changes, on three days whose `Last-Modified` moved: not knowable from one copy, so compare the day's filing numbers with the bulk `FILE_NUM`s and with `docquery`. Are amendments in it? Are any paper filings in the electronic archive? Electronic `FILE_NUM`s of 2024's `indiv` that the window lacks, and 20 of them tried at `docquery`.

**Q2 — The race.** Each parser on the race week, in the same container, one at a time: wall time, CPU time, peak resident memory, output size, filings that fail or warn. Agreement: records and dollars per record type per filing, every difference explained. Licence, last release, how a new FEC format version reaches it. From the rates: the projected time and disk for 2024, for all cycles, and for a weekly increment. **Decision line:** our own reader if it agrees with `fastfec` on every record type's count and dollars, or every difference is `fastfec`'s error, and its peak memory stays under 8 GB; else `fastfec`. `fecfile` only if both others fail filings it reads.

**Q3 — The census (2024).** Every form and record type in the window's 2024-cycle filings: filings, rows, dollars, and which file fundlens reads holds it, if any. Types in none are listed with one line each on what they are. Format versions seen.

**Q4 — The join.** Raw Schedule A to `indiv` and `oth` on (`FILE_NUM`, `TRAN_ID`): matched, raw only, bulk only, repeated keys. Bulk rows of paper filings apart, as they cannot match. Q9's figures for the six national parties are reproduced, or the difference explained by the bulk files' later dates.

**Q5 — The named schedules.** For each of Schedule C, Schedule D, Form 5 contributors, Form 9 contributors and Form 3L's bundlers, over counted filings (Q6's rule):
- filings, rows, dollars, distinct filers, the ten largest; for loans and debts, distinct items at their latest balance, beside the raw row sum, to show the inflation;
- fill rates for name, employer, occupation, address and date, and `IND` against other entities: whether a row could feed donor resolution as `contribution`-like evidence;
- what `indiv` and `oth` already hold of it (types `19`, `19J` and `16C`–`16R`), by the same join;
- what FEC's API holds of it: five filers' rows compared, and the calls a full 2024 pull would take;
- the page question it would answer, in one sentence, with 2024's clearest example;
- for Form 9, whether a raw filing tells an amended report from a second one, which project spec §6.4 says the bulk file cannot.

**Q6 — Which filing counts.** For every 2024 committee with an `INDV_ITEM_CONTB`, the sum of the itemized line over the filings each rule picks, one per reporting period:
- R1, the latest filing, paper included;
- R2, the latest electronic filing;
- R3, the latest filing with any itemized row or a nonzero itemized line;
- R4, the filings the bulk rows name.

Per rule: committees and dollars within 1% of FEC, over and under. The residue splits into the rule picking wrongly and **FEC's figure lacking a report the filings hold** (the NRCC's September 2024, e-filing 1833804, $4,778,633.02, is the known case), since a rule must not lose for being right where FEC is short. The DSCC's June 2024 (1804570, $5,918,977.17) and the NRCC's September are shown under each rule. How each treats a **Superseded filing**. The API's most-recent flag on every filing where the rules differ, up to 200. **Decision line:** the rule proposed, and the committees it still gets wrong.

**Q7 — The bulk files' gaps (2024), NEU-2206's.** Under Q6's rule, by committee type, conduits apart: missing rows and dollars, missing reports and dollars, and the net and gross difference between filed cents and bulk whole dollars, sign errors apart (the DCCC's $50,000 written as −$50,000). The 20 committees with the largest gaps. What recovering them does to the number of committees within 1% of FEC.

**Q8 — The filed line and the memo parent (2024), NEU-2404's and NEU-2275's.** Rows, committees and dollars where the filed line differs from `fec_line`, each direction apart, with the 20 largest; DemocracyFirst PAC's two rows ($57,496, filing 1748864) among them. Memo lines `04_contribution.sql`'s orphan rule counts, by what `BACK_REF_TRAN_ID` says of the parent: in bulk, a non-memo row bulk omits, itself a memo line bulk omits. Republican Leadership Fund (`C00838169`) and John Huffman for Congress (`C00858654`) among them.

**Q9 — Paper.** The whole paper archive by cycle: filings by form, rows and dollars by schedule, Senate campaigns apart. What its Schedules C and D hold for Senate campaigns before 2019. Failures of the adopted parser. **Decision line:** read or not, by §1.1's worth-ingesting test.

**Q10 — Older years.** For each cycle 2002 to 2026, the largest day zip under 500 MB: format versions, filings that fail, record types with no column list. The first cycle the adopted parser reads at 99% of filings or better.

**Q11 — The box.** The adopted parser on the race week in production's worker: wall time, peak memory, free disk before and after. One script copied over as a file, not pasted, then one command the user runs in the Terminal panel. Not while the weekly run or another hand command is running. From it: the cost of 2024, of every cycle and of a week's increment on the box, against `docs/capacity.md`'s triggers (a weekly run of 6–8 h, about 300 GB of disk) and the 136 GB free on 2026-12-02.

**Q12 — The shape of an ingest.** What bronze would keep (the daily zips as downloaded, 98 GB for all cycles, or 39 GB for the window, per ADR-0002) and how a rewritten day is noticed. How a raw record reaches silver for each yes. The cycles it covers. An estimate per work ticket in files touched, not days.

### 4.3 Nothing here waits

Archive sizes come from a listing, coverage from a join, and the box's cost from one week's parse. No check needs a scheduled run, a soak or elapsed time, so there is no validation ticket.

## 5. The document

`docs/spikes/raw-electronic-filings.md`: a header table (run times, SHA, container, DuckDB and parser versions, each input's URL, `Last-Modified` and size); **Headline**; **How to re-run**; Q1–Q12; **Recommendation**: a table with a row per schedule and per use (missing rows and reports, cents, filed line, memo parent, paper), each yes or no with its page question, its dollars and its order; **Proposed tickets**, each with a title, two sentences and its blockers. "Not worth it" is a valid recommendation for any row or for all of them.

## 6. The checkpoint

Once the document is committed, `/implementit` **stops** and asks, one question at a time, with the measured figures in each:

1. Whether raw filings become a source at all.
2. The parser, if Q2's decision line was not met cleanly.
3. The which-filing rule, with the committees it still gets wrong.
4. Each schedule's yes or no, and the order.
5. Paper: read or not.
6. The cycles to cover, and what bronze keeps.
7. The ticket list.

If the answer to 1 is no, 2 to 7 fall away, §9 and §3.2 record the reason, and no ADR is written. NEU-2206, NEU-2404 and NEU-2275 are put to the user to cancel, not cancelled.

## 7. After the checkpoint, in the same PR

- **Project spec §9:** the source, the parser, the which-filing rule, what is read and what is not, each decision with its rejected alternative. **§3.2:** the two archive rows corrected, and what moves to §3.1 with the ticket that will catalogue it. **§1 and §10:** the M5 lines.
- **An ADR**, the next free number in `docs/adr/`: raw filings as a source beside the bulk files, which of the two wins where both hold a row, the parser, and the which-filing rule.
- **Glossary:** Raw filing and Filed line adjusted if the checkpoint changes them, and a term for any schedule accepted.
- **Linear:** the accepted tickets created in P-NEU-107's M5, in the global three-heading form, with blockers as relations. **NEU-2206** loses steps 1 and 2 and their two checkboxes, and points to Q6, Q7 and the ADR. **NEU-2404** loses its measuring step and checkbox, and points to Q8. **NEU-2275** gets Q8's count. Verified checkboxes on NEU-2181 are ticked. No status is changed.

## 8. Acceptance criteria

Each is checkable in one sitting, by reading the merged PR or running the block it names.

- [ ] `docs/spikes/raw-electronic-filings.md` is merged with measured archive sizes, electronic and paper, by year, and the script that lists them.
- [ ] All three parsers' wall time, peak memory and failures on 2024-07-15 to 2024-07-21 are given, with their agreement per record type (or the document names the cut that limited `fecfile` to one day).
- [ ] The adopted parser's time and peak memory on that week on the production box are given, with the projected cost of 2024, all cycles and a week.
- [ ] The census lists every form and record type in 2024's filings, with rows, dollars and the bulk file that holds it, if any.
- [ ] Each of the five named schedules has 2024 rows and dollars, what `indiv` and `oth` already hold of it, what FEC's API holds, and its page question. Loans and debts are at their latest balance.
- [ ] NEU-2206's gaps are sized for all 2024 committees in rows, reports and dollars, by committee type, with conduits apart, and Q9's six-party figures are reproduced or the difference explained.
- [ ] The which-filing rules are scored over every 2024 committee with an itemized figure, the DSCC and NRCC cases are shown under each, and one rule is named.
- [ ] Filed-line differences from `fec_line` are given by direction, and orphaned attributions by what their parent is.
- [ ] Paper filings are counted by cycle, with a read-or-not line.
- [ ] §2's four asserted facts are each confirmed or corrected.
- [ ] The document ends with a yes or no per schedule and use, and a ticket list, and the checkpoint was held before §9 was written.
- [ ] Project spec §9 is no longer a stub, §3.2's two rows no longer say "NEU-2181 decides", and the ADR is merged if raw filings were accepted.
- [ ] The accepted tickets exist in Linear, and NEU-2206, NEU-2404 and NEU-2275 carry §7's corrections.
- [ ] No change under `src/`, `sql/`, `frontend/` or `tests/`, no new dependency, and no API key in the PR. Work files are removed from the Mac and the box.

## 9. Out of scope

- Any ingestion code, catalogue entry, fixture, silver, gold, API or page. The checkpoint's tickets hold them.
- Changing `fec_line` or the orphaned-attribution rule (NEU-2404, NEU-2275).
- Profiling Form 13 or any other schedule the census turns up beyond its one line.
- Joining paper filings to bulk rows row by row: they carry no transaction id.
- The unofficial Senate e-filings 2008–2018 (project spec §1), and Form 1 and Form 2 registrations.
- Measuring the gaps in any cycle but 2024. Q10 says only whether older filings can be read.
