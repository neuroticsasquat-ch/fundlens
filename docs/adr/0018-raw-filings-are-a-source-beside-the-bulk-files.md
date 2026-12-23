---
status: accepted
---

# Raw filings are a source beside the bulk files, read by our own reader, one filing per amendment chain

**Partly built:** NEU-3152 extracts the day zips and NEU-3153 reads them in transform (`fundlens.fec.raw_filings`) and writes silver `raw_filing`. NEU-2206 uses their Schedule A rows to correct and complete `indiv` and `oth` (`sql/raw_receipt.sql`), and NEU-2404 gives each matched row its filed line (`fec.lines.placed_line`). NEU-2275 takes a memo line's parent from `BACK_REF_TRAN_ID` (`raw_memo_parent`, `sql/raw_receipt.sql`) for the orphaned-attribution rule. NEU-3154 reads their Schedule C records into silver `loan`, one row per loan at its latest balance, and NEU-3155 their Schedule D records into silver `debt`, one row per debt at its latest balance, and NEU-3156 their Form 3L `SA3L` lines into silver `bundler`, one row per line. NEU-3157 fetches the paper filings since 2019 that the bulk files name (`fec.paper`) and reads their covers (`fec.raw_filings.ensure_paper_parsed`), so that R1 counts a paper amendment. The rest of M5 (NEU-3158) uses the rows.

fundlens read only FEC's bulk files. They drop what committees filed:
- whole Schedule A rows, and whole reports;
- cents;
- the line a row was filed on, and a memo line's parent;
- loans and debts in detail, and Form 3L's bundlers by name.

FEC publishes every electronic filing as filed, in a daily archive. NEU-2181 measured it for 2024 (`docs/spikes/raw-electronic-filings.md`, 2026-12-17). Conduits apart, the bulk files lack 2,584,765 itemized-line rows ($293.1M) from reports they hold, and 394 reports ($125.9M) whole. With these recovered, 13,385 of 13,671 committees fall within 1% of FEC's itemized figure, against 11,571 on bulk rows alone.

## Decision

1. **Raw filings are a source beside the bulk files.**
   - Extract keeps FEC's daily electronic-filing zips in bronze as downloaded (ADR-0002). It lists FEC's bucket and downloads a day again when its size or `Last-Modified` changes, because FEC adds filings to past days.
   - Paper filings since 2019 that the bulk files name are fetched by file number from docquery, into `bronze/paper/<file number>/`, each as downloaded. They are read by FEC's paper formats (`P1.0` to `P3.4`, vendored beside the electronic lists), for their cover and census only: a paper line carries no transaction id to join a bulk row by, and the bulk files hold FEC's keying of it already.
   - FEC's paper archive is not read.
2. **Where both hold a row, the bulk row stays and the raw filing corrects it.** A row joins its raw record by (`FILE_NUM`, `TRAN_ID`), the key's letters in capitals on both sides: the bulk files capitalise every `TRAN_ID` and the raw filing keeps its filer's (NEU-3265).
   - The raw record gives the filed amount with cents, the filed line and the memo parent.
   - A memo line is a gift of its own only when its parent is no memo line and no row of `indiv` or `oth`: a parent the bulk files hold and one the raw filing adds are both rows, and the line attributes them (NEU-3285). The alternative, dropping the recovered parent when it has memo lines, would keep the bulk files' attributions and lose the row the committee itemized, with its date, donor and cents.
   - A counted filing's Schedule A row that no bulk row has is added, marked as from a raw filing.
   - Bulk rows whose `TRAN_ID` is the row's followed by `S000`, `S001` and so on are that row, split by FEC (NEU-3158).
   - A row is not added when bulk holds it under a file number the raw filings lack (same committee, `TRAN_ID`, date and amount): FEC's daily archive does not hold every amendment (NEU-3158). The alternative, leaving the whole replaced filing to the bulk files, drops the gifts under $200 that the bulk files omit before 2015, and needs a guess at which unknown filing replaced it.
   - A lump-sum line is not added (NEU-3313): one Schedule A line for all of a filer's small gifts, named unitemized, non-itemized (with the spellings filers use) or lump sum. It is individuals' unitemized money, whatever entity type the filer gave the line, which FEC reports as its own figure and its bulk files do not itemize; Obama for America's were $245.8M of 2008 and $233.6M of 2012. The name is the only test. The alternative, dropping rows over the contribution limit, would drop super PACs' real receipts and keep most lump lines, which are small. Anonymous, various and small-donor lines stay.
   - Where no raw filing is read (paper before 2019, cycles not yet backfilled), the bulk rules stand: `fec_line`, the orphaned-attribution rule, whole dollars.
3. **The parser is our own.** DuckDB reads each file's records. FEC's column list for the file's format version names each record's columns; the lists are vendored. Dollar fields are found by name. A line that is not UTF-8 is read again as Latin-1. One pair of double quotes wrapping a field is taken off, since some filers' software writes them, an empty field as `""` (NEU-3311). A day is parsed once, and again when its zip or the reader changes. No dependency is added.
4. **One filing counts per amendment chain: the latest.** A chain is a filing and every amendment that names it, through the header's `FEC-<number>`. A paper filing, whose header names none, joins by committee and coverage end: a paper Form 3, 3X or 3P is taken to amend the lowest-numbered electronic one of its committee that ends on the same date, and is in that chain, counted if it is the latest. A report amended on paper therefore counts the paper filing, whose loans, debts and bundlers are not read: only its cover is. No earlier filing of a chain counts, even where FEC's own figure adds it (a superseded filing, `CONTEXT.md`). Where two chains of one committee end on the same coverage end, only the later chain counts: a committee sometimes files a report again as a new filing that names nothing (Q6h).
5. **What is read:** Schedule A, Schedules C and D (each loan and debt once, at its latest balance), and Form 3L's bundlers. Form 5's and Form 9's contributors are not read.

## Considered options

- **The bulk files alone**, with heuristics for what they drop. This was the state before: `fec_line` infers the line, and the orphaned-attribution rule infers the parent. The raw filings show the heuristics wrong on 17,753 rows ($242.2M) for the line, and the rule double-counting 40 lines it should not count.
- **The raw filings in place of the bulk files.** Declined: the bulk files carry FEC's keying of paper reports, which no raw filing replaces before 2019, and every rule fundlens has is written against them.
- **`fastfec` or `fecfile` as the parser.** `fastfec` gave the same rows and dollars on every record type, but it is a dependency, 8× slower in the spike, and a new FEC format waits on its maintainers. `fecfile` is in early testing, and double-counted one filing.
- **Other which-filing rules**, each scored over 13,673 committees (Q6):

  | Rule | Within 1% | Why declined |
  | --- | --- | --- |
  | The latest electronic filing of each chain, paper left out | 13,391 | Counts the electronic original that a paper amendment replaced |
  | Latest per coverage end | 13,400 | Closer in dollars only because it counts superseded filings, as FEC does (FEC flags 51 of its 54 extra filings most recent, Q6h) |
  | Latest with itemized rows | 13,376 | |
  | The filings the bulk files name | 13,282 | Misses the reports the bulk files lack, the DSCC's June 2024 among them |

- **FEC's API** for loans, debts and missing rows. It is limited to 60 calls an hour, and its Schedule C endpoint ignores the cycle.
- **FEC's paper archive.** Over 99% of its Schedule A money is 2006–2018's, 64% of it Senate campaigns'. FEC keys paper receipts into the bulk files, as Q1g finds for 2024's; that was not measured for 2006–2018. What it alone would add is old Senate loans and debts. Since 2019 it holds almost none of the paper filings FEC lists.

## Consequences

- **Bronze grows in R2** by 39 GB for the 2023-on window, and by about 57 GB more if 2008–2022 is backfilled. The parsed Parquet is in R2 too (about 12 GB for the window and 19 GB more for 2008–2022): the box holds only the day being parsed, unzipped, and that, not the zips, is what the backfill's `docs/capacity.md` check is for (NEU-3158; the spike expected the Parquet to stay on the box).
- **A weekly run re-reads the days FEC changed**, mostly the last few days, plus FEC's occasional bursts of old days.
- **Formats 5.0 to 7.0 are read for the 2008, 2010 and 2012 cycles** (8.0 begins in September 2012) (NEU-3158). 2007's filings, which the 2008 cycle holds, are 5.3, comma-separated with a header of its own shape; the reader reads those for their cover and census, formats 6 and 7 for Schedule A as well, and takes Schedules C and D and `SA3L` from format 8.0 only, because silver `loan`, `debt` and `bundler` read them by position, which 8.0 to 8.4 keep and 6.x and 7.0 keep only in part (`SD`, `SC2` and, from 6.2, `SC` are the same; `SC1` and Form 3L's bundled lines are not). A format is read whole or not at all, so until those models read by name those cycles hold no loan, debt or bundler from a raw filing of 5.x to 7.0. A format before 6 has no dollar field read for its disbursement records either, so a failed cast there is not counted.
- **FEC's format 8.5 has no published column lists** in its archive. The reader reads it with 8.4's until FEC's lists are vendored, and a test guards that their field counts match.
- **A row's amount, line and parent can differ by cycle in kind:** filed values where a raw filing is read, bulk values and inferences where none is.
