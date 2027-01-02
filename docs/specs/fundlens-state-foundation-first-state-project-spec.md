# fundlens: state foundation + first state — project spec

Linear initiative: fundlens (I-16). Project: P-NEU-141. Team: NEU. Glossary: `CONTEXT.md`. Decisions: `docs/adr/`, above all ADR-0015 (layout), ADR-0016 (local races) and ADR-0017 (donors across jurisdictions). Original brief: `docs/campaign-finance-handover.md` (its Phase C).
This spec is the shared reference for every ticket in the project. It is read with the v1 spec ("v1 §n") and the every-FEC-dollar spec ("EFD §n"), which stand unchanged for federal data. A ticket needs its own `/planit` spec only where this document is silent.

## 1. Purpose

fundlens covers federal races only. Nobody offers a free view of one person's federal and state giving together (handover §2). This project carries jurisdiction through the pipeline, gold, API, site and dataset, then ships **Massachusetts** as the first state: every office and kind of money its regulator publishes, every cycle since 2002, ballot measures with the money on each side, and donors matched across federal and state. It ends with a playbook for adding a state and a ranked survey of the others.

**Non-goals**, each with its reason:

- Any other state: each later state, or batch of similar states, is a project of its own, opened from the playbook (§12).
- Election results: the state's winner flag is not read.
- State lobbying data: not campaign finance.
- Candidates who file with a town or city clerk. The regulator's year files do not have their money: 2024's hold no municipal report (types 110–116). City councilors file with the state only in cities over 65,000.
- Industry coding, payee resolution and organization resolution: ADR-0011 and ADR-0012 stand.

## 2. Decisions

All made by Tom on 2026-12-17.

| Area | Decision | Rejected, and why |
|---|---|---|
| Project boundary | One project: the foundation and one state, end to end. | A project per state from the start (the first would carry the shared work unannounced); one project for all states (it never closes, and its spec would precede knowing what they publish). |
| First state | Massachusetts. | Washington: about ten years of data, employer on 30% of individual rows, and a commercial-use condition. Texas: employer fill unmeasured. New York: almost no employer. Pennsylvania: no record ids or contributor types. Colorado: no candidate ids, offices or districts. |
| Money | Every kind the federal site shows, where the state publishes it (§5). | Receipts only. |
| Offices | Every office in the regulator's files. | Statewide and legislature only. |
| Races | State seats from a seat calendar. Any other race exists only where the state marks a filer as on the ballot (§6, ADR-0016). | Races made from filings alone: they invent elections in off years. |
| Race candidates | Whoever's filings in the cycle name that office and district as the one sought, with a ballot flag where the state gives one. | Ballot flag required: the flags have gaps, and the legislative list does not apply them. |
| Time | The same two-year cycles as federal. Odd-year elections are in the even cycle that holds them. | The state's own periods, or calendar years: a donor's federal and state giving could not be added up by cycle. |
| Ballot measures | A party to money of their own, beside race, with a page (§7). | Treating a measure as a race; committee pages only. |
| Donor totals | One total, split by jurisdiction. The page names the jurisdictions fundlens holds. | Separate totals never summed. |
| Donor matching | Joined on public pages only once a labelled sample reaches **95% precision** (§8, ADR-0017). | The federal figure (about 0.81) as the pass mark: it is scored against DIME's own imperfect labels. |
| Site | A section per state. Federal URLs do not change. | One mixed cycle page; a site per state. |
| Launch | Live in stages. Every state page says what is not loaded yet. | Hidden until complete. |
| Weekly run | Each jurisdiction has its own build. A failed state keeps its live build, the rest publishes, and the state's own monitor alerts. | Failing the whole run; a separate schedule, which would rebuild gold twice a week. |
| Dataset | Same tables, state files under `jurisdiction=<ST>/`. Federal paths do not change (ADR-0015). | Mixing state rows into the cycle folders; a `v2/`. |
| Terms | CC BY 4.0 for fundlens's work, and a notice per state. Where a state's law limits use of contributor lists, write to its agency before its rows enter the dataset. | Leaving restricted states out of the dataset. No such limit was found for Massachusetts: a keyword scan of M.G.L. c.55 §§1–37, not a legal opinion. |
| History | Every cycle from 2002, the first year published. 2024 first, the rest as a backfill. | 2020 onward. |

## 3. Foundation

### 3.1 Layout and builds

- A build belongs to one jurisdiction and one cycle. `US` is the default everywhere, so every existing command means what it meant.
- Federal keys stay as they are (v1 §3.4). A state's keys put `jurisdiction=<ST>/` before `cycle=`: `bronze/jurisdiction=MA/cycle=2024/<file>/<date>.zip`, `silver/contribution/jurisdiction=MA/cycle=2024/build=<b>/…`, `markers/jurisdiction=MA/cycle=2024/build=<b>/<step>.json`. Local paths mirror them. `paths.py` is the only place that knows this.
- `markers/live.json` gains `"jurisdictions": {"MA": {"2024": "<build>"}}` beside `cycles`, which stays federal. `gold.meta` gains a `jurisdictions` jsonb of the same shape as `cycles`.
- CLI: `--jurisdiction MA` on `extract`, `seats`, `transform`, `resolve`, `load`, `publish` and `run`.

### 3.2 Ids

- A state id is `<ST>-<the regulator's id>`: `MA-15637`. It serves as `committee_id` and `candidate_id`. Massachusetts gives a candidate and their committee one filer number, so that candidate has a row in each table under the same id.
- `source_record_id` is the regulator's item id; `source` is `ocpf`, `jurisdiction` is `MA`. Silver's `(cycle, source, source_record_id)` keys already hold.

### 3.3 Code shape

- A state is a package `src/fundlens/states/<st>/` (catalogue, extract, seats) and a folder `sql/silver/<st>/`, whose models write the canonical silver tables. No plugin system: the interface is the silver schema, and one shared set of checks every jurisdiction's build must pass.
- Federal models and checks stay where they are. A check that states a rule of FEC's runs for `US` only; a check that states a rule of the schema runs for every jurisdiction, or for every state where the table is a state-only one (§7).

### 3.4 Gold, API, site

- Gold: `jurisdiction` on `race`, `candidate`, `committee`, `cycle`, `reconciliation`, `search_entity` and every table whose key is a cycle with something jurisdictions share: `cycle` is keyed `(jurisdiction, cycle)`, `donor_cycle` `(donor_id, jurisdiction, cycle)` and `payee_cycle` `(payee_id, jurisdiction, cycle)`. A table keyed by a committee, candidate or race id needs no new key, since the ids carry the state. New `donor_jurisdiction(donor_id, jurisdiction, amount, contribution_count)`. `donor.total_all_cycles` is their sum.
- **The equality check** is a command, `fundlens compare-gold`: for each table, both `EXCEPT ALL` directions between two gold schemas over the columns they share, on `US` rows, reported per table. `gold.meta` is left out.
- **One set of models** builds both jurisdictions' rows (NEU-3129). A state's differ in these ways:
  - A figure of a kind of money the state's build does not hold, or no state has, is NULL, never 0: `gold_state_money_null.sql` holds each of those figures to that, and a federal one to never being NULL for it. Individuals' money, self-funding and refunds are never NULL: every state's build has `contribution`. No state has joint fundraising transfers, communication costs, party coordinated expenditures, a non-contribution account or FEC's other lines. `outside_spending_total` is NULL where every kind is. The API's fields are nullable to match, and the site leaves the column, bar or section out (below).
  - A committee's gifts to candidates (`total_to_candidates`, `total_committee`, `race_top_committee`, `committee_top_recipient`) come from the recipients' receipts, the only side a state's `committee_transfer` has (§5). A giver with no committee row in the cycle is left out of `race_top_committee`, having no page for it; its money stays in `total_committee`.
  - `total_refunds` is the counted rows below 0, since a state has no FEC line.
  - A candidate's reported figures are their committees' in every cycle, with those committees' `source_file`.
  - `race_candidate.on_ballot` is silver's; NULL where no ballot list covers the race, as for every federal one.
  - `office`, `district` and `slug` are the race row's, and a state race's name in search is its slug's words: `2024 MA House 3rd Suffolk`.
  - While `donor_id` is NULL a state has no row in a donor table, and in `candidate_gift_size` only the `unitemized` one, a reported figure that names no donor.
  - Once a state's cycle has a gift with a donor, a gift the join guard left without one counts under its contributor key: one key is one contributor in `candidate_cycle.contributor_count` and one gift size in `candidate_gift_size`, whose `donors` counts it (NEU-3138, 2026-12-31). So the buckets still add up to `total_individual`, and a person refused under two spellings is counted twice. Such a gift is in no donor table, but for a ballot measure's top donors, where it is under its contributor key (§7, NEU-3458).
  - A joined donor's display name, employer, occupation and address are chosen from their federal lines, attributions included, and from state gifts only where no federal line reports one, so a federal page never renames them, though a blank may be filled (NEU-3136). Their total, spans, key count, top recipients and search row do change: those are the donor page's and search's. Top-donor lists are keyed by a race, candidate or committee, so each ranks on its own jurisdiction's money.
  - `reconciliation` can list a state's committees, but has none of Massachusetts': OCPF gives no itemized figure, and its reports' spending is every payment, own money moved included, not operating expenditures alone, so `reported_operating_expenditures` stays NULL (NEU-3144).
  - A payee is one row over every jurisdiction, and `payee.total_all_cycles` is its `payee_cycle` rows' sum. **Its federal payments alone decide** whether its key has a page (EFD §5.4's person rule) and its display name, city and state, where it has any; a state's fill only a blank. So a state changes no federal `payee_id`, no `committee_top_payee` link and no `payee_lookup` row. `payee_top_payer` carries `jurisdiction` and ranks each one's 100 committees apart, so no federal rank moves (NEU-3144).
- A federal page's figures never include state money, and the reverse. The donor page, search and payees are the places the two meet.
- API: existing routes are unchanged and federal. New: `/v1/states`, `/v1/states/{state}/cycles/{cycle}`, `/v1/states/{state}/cycles/{cycle}/races`, `/v1/states/{state}/races/{cycle}/{office}/{place}`, `/v1/states/{state}/measures/{cycle}/{number}`. `/v1/candidates/{id}`, `/v1/committees/{id}` and `/v1/donors/{id}` accept state ids and carry `jurisdiction`.
  - `{state}` is the code `/v1/states` gives (`MA`). `{office}` and `{place}` are the slug's own segments, so a special race's place ends in `-special`; there is no `?special=1` (NEU-3130).
  - The races come as one group per office, in the site's order below, each office's by place and then number (OCPF gives a seat added later a later code, so its codes would split a county). A race is a federal one's response with `on_ballot` on each candidate; federal responses do not have the field.
  - A state's cycle lists its ballot measures by number, each side with `raised`, `in_kind`, `spending` and `committee_count` (§7). A measure's own route adds each side's committees, one on another measure too marked `is_shared`, and its top donors (NEU-3140). A top donor of the kind `contributor` has a name and an amount and no id, having no page (NEU-3458).
  - A committee's cycle lists its `ballot_measures`, each with its number, title and side; empty for every federal one (NEU-3141).
  - `/v1/search` finds a ballot measure by its number and title: kind `ballot_measure`, its `aliases` its path on the site.
  - A cycle's coverage is its own build's; `/v1/states` claims a kind only when every cycle holds it.
  - `/v1/committees/{id}/contributions` and `/v1/candidates/{id}/contributions` read the state's silver for a state id. A page of spending the state has not loaded is empty.
  - `/v1/donors/{id}` gives the total's split (`jurisdictions`, federal first), its cycles by jurisdiction and each top recipient's jurisdiction, read from the recipient's id. `/v1/donors/{id}/contributions` pages the donor's gifts of every jurisdiction in one list, newest first, each naming its own; record ids are each regulator's own, so equal ones are ordered by jurisdiction. The cursor holds the build of each jurisdiction in its cycle (NEU-3136).
- Site: `/ma`, `/ma/<cycle>`, `/ma/<cycle>/<office>/<place>` (`/ma/2024/house/3rd-suffolk`), `/ma/<cycle>/question/<number>`. The first segment matches only a state `/v1/states` lists, so it never shadows another route. Candidate, committee, donor and payee pages are shared. `/ma` and `/ma/<cycle>` reuse the federal home and cycle pages' components: the cycle's totals, the coverage note, then its races grouped by office (statewide, Governor's Council, Senate, House, then local offices by place), each with its candidates' totals.
  - A state race's page path is its slug, and its label the slug's words, since `district` is a code (NEU-3131).
  - A state's page leaves out what the state has no data for: a column or chart series NULL on every row, a reported figure OCPF does not give, top donors and gift sizes until its givers are resolved. A dash is only for a figure other rows have.
  - A measure's page has each side's `raised`, `in_kind` and `spending` side by side and never added up, then its committees, then its top donors, ten until all are asked for. `raised` NULL is "not reported", either other figure is left out where it is NULL for both sides, and top donors wait for the cycle's `donor` coverage, as elsewhere. `/ma/<cycle>` lists the cycle's measures above its races, and a committee's page lists its own with its side. Switching cycle on a measure goes to the cycle's page: the same number there is another question (NEU-3141).
  - A race shows `on_ballot` as "On the ballot" or "Not on the ballot", and has no such column where every candidate's is NULL, as in every legislative race (ADR-0016).
  - Top donors are on a state's race, candidate and committee page once that cycle's coverage says `donor` is loaded, an empty list included; before that the section is absent whatever the list holds (NEU-3137).
  - A donor's page gives the total, then its split, then a row and a stacked bar per cycle with a part for each jurisdiction, and the jurisdiction of each top recipient and gift. A donor of one jurisdiction has only its name beside the total. A cycle with nothing in a jurisdiction is a dash there, since fundlens may not hold that cycle of it. Under the total, every donor's page says what it covers: federal giving, and that of each state whose donors are loaded or in which this donor has money, from the state's first cycle here. A live state whose coverage lacks donors is said to be not all matched yet, since some of its cycles may be (NEU-3137).
  - The methodology page's figures for a state's join check are `frontend/src/domain/joinChecks.ts`, empty until one passes (NEU-3137).
  - The header and the menu link each live state. Under a state's own path the cycle switcher lists the state's cycles; on a candidate's or committee's page it lists the federal ones, and the page has its own picker. With no state live, all are as they were.
- Coverage note: `/v1/states` says, per state, which kinds of money are loaded, whether its donors are (`donor`, once every cycle has a race with top donors) and its ballot measures (`ballot_measure`), the cycles and the source date. Every state page shows it.

### 3.5 Weekly run

`fundlens run --scheduled --dataset` runs the federal steps through resolve as now, then each state's extract to resolve for the current cycle, then one load, one publish and one snapshot. A state's failure is caught at its boundary, reported to Bugsink and to its own Kuma monitor (`KUMA_PUSH_STATE_MA`), and the load reads its live build. Exit codes do not change: a state's failure alone exits 0. A federal failure fails the run, as now.

As built (NEU-3133):

- Only `--scheduled` builds states, and only a state that has a live build. Its first build is compared with live gold and published by hand, and one taken out by hand stays out.
- A state's build has the run's build id, so a resume finishes both, and one load and one publish take them together. Each gets its own markers and prune.
- The monitor is pushed up only once that state's build is published. It is pushed down when the build fails, and when it was published without an API response its source should have given (§4), which the `extracted` marker records so that a resume says it too. A run whose federal steps fail says nothing about a state that built.
- Resolve is among a state's steps once its joins have passed §8's check: once its `State.join_threshold` is set (NEU-3138). It runs after the federal resolve of the same run, against what that left. One that dies part way leaves its keys recorded in the working file, and the next resolve, of any cycle and jurisdiction, forgets them first, so it cannot stop the federal run a week later.
- After its steps, the state's other live cycles are restamped (NEU-3451). A resolve stamps one cycle, and a donor can come to fail the join guard, or to pass it, at any resolve. So each other live cycle that was resolved gets its `donor_id`s from the crosswalk and the guard again, with nothing linked, and is written only if one changed. The run prints how many gifts of each cycle changed donor. A failure is the state's, like its resolve's: its new build is not loaded. After each state's steps, whether they failed or not, a live build that a rewrite left half-written, in this run or an earlier one, is put back from the local copy, since the shared load reads it. It fails, too, on a cycle whose stamped keys are not in the working file, as after a `resolve --full`, rather than take their donors off.
- The boundary covers the shared load. A load that fails with the states' new builds is run again with their live ones. If that passes, the new builds are what failed, and each of those states is reported; if it fails too, it is a federal failure. The cost is a second load, only in a week that would otherwise not have published. With several states the first load does not say which broke it, so all of them wait.

### 3.6 Dataset

State files join the dataset with their first production build; `donor_id` is null until §8's check passes. They go to `v1/<snapshot>/<table>/jurisdiction=MA/cycle=<c>/`, and `manifest.json` lists them under `jurisdictions.MA` (its cycles' builds and tables), leaving `cycles` and `tables` federal. `contribution/cycle=*/` therefore reads the rows it always did. `donor.parquet` and `crosswalk.parquet` stay shared; the CHANGELOG says that `donor` totals now include state giving, and adds a `total_federal` column. A new table (§7) follows EFD §8.

## 4. Massachusetts: sources

Regulator: the Office of Campaign and Political Finance (OCPF). Measured on 2026-12-17 from its 2024 files.

| File | Where | Holds |
|---|---|---|
| `reports` | `https://ocpf2.blob.core.windows.net/downloads/data2/ocpf-<yyyy>-reports.zip`, 2002–, rebuilt nightly | `reports.txt` (one row per report, with its totals) and `report-items.txt` (every item). 2024: 42,835 reports, 535,058 items, 19.0 MB |
| `filers` | `…/data2/ocpf-filers.zip` | Every filer, as it stands today: 10,227 |
| `outside_spending` | `…/data2/independent-spending-report-data.zip` | Reports of independent and other outside spending, by spenders with no account of their own and by some bank-reported committees (8 of the 17 names in the 2024 cycle): 2,990 reports, 14,062 items, 2006– |
| `ballot_measures` | `https://api.ocpf.us/reports/ballotQuestions/byQuestion/<yyyy>` | Each state question with its supporting and opposing committees, 2006– |
| `ballot_flags` | `https://api.ocpf.us/reports/…?onBallot=true`: `statewide/ytd/<y>`, `county/ytd/<y>`, `mayoral/depository/<y>`, `cc/ytd/<y>` | Filers on the ballot that year |
| `special_elections` | `https://api.ocpf.us/reports/specialelections/<yyyy>` | Each special election's office, district code and dates. Entries found from 2010; none for 2004 |
| `districts` | `https://api.ocpf.us/districts` | 365 district codes and names |

- Files are UTF-8, tab-delimited, with quoted text, CRLF and some embedded newlines. They hold the latest version of each report only, so no amendment rule is needed.
- A cycle's bronze is its two year files and a dated copy of the others.
- **The API is the website's own and undocumented.** Each run saves its responses to bronze. A failed or malformed response is not fatal: the transform reads the newest good copy, and the run reports it to Bugsink and the state's monitor.
- Fetches use a generic client name.

## 5. Massachusetts: counting rules

**Bank-reported committees file the same money three ways**: deposit reports (type 60) itemize gifts, bank reports (70) list every credit and debit, and year-end reports (11) give totals. Everyone else itemizes on periodic reports. Each dollar is counted from one of them.

| Silver table | From | Notes |
|---|---|---|
| `contribution` | Items 201, 401; 206 and 332 as self-funding; less 305, a deposit report's refund of a card gift | A 201 or 401 in the candidate's own name is self-funding (2024: 232 deposit items, $111,391.57). A 332 names the shop the candidate paid, so its giver is the candidate |
| `committee_transfer` | 202, 402, 209 | `Related_CPF_ID` names the giver on 3,665 of 2024's 4,967 items 202. One without it is a committee by name match, else an organization (2024: 140 and 1,160 of 1,302, and two on bank reports, NEU-3127). A 305 with no first name is read the same way |
| `organization_receipt` | 203, 211, 403, 405 | ADR-0011 |
| `operating_expenditure` | 311 from bank reports (70, 71, 72); 301–304, 307, 308, 310, 314, 316, 317, 319 and 320 from periodic reports (10, 15, 36, 37, 40–52) | Payee is `Clarified_Name` where filled (15,273 of 61,088 items 311), else `Name`. Purpose is `Clarified_Purpose` where filled (46,811), else `Description`. Own money moved and independent expenditures are kept and not counted (§9, NEU-3142) |
| `independent_expenditure` | 315; `outside_spending` type IE | §9 |
| `electioneering_communication` | `outside_spending` type EC | §9 |
| `reported_total` | Report totals: 11, 12 and 14, and the bank reports of the months none of them covers; periodic reports summed for everyone else | Periodic reports cover consecutive periods and do not overlap, but an IEPAC's year-end (36, 37) holds its 7-day and 24-hour reports (64), which count only until it is filed. External activity reports (13) are not added: their money is paid into the account later (NEU-3128) |

Never counted as money:

- Late contribution reports (61) and their items: 102 of the 103 receipts on 2024's repeat another report's.
- Sub-items (312, 318, 351, 354, 951, 952) and the reports that hold only them (63, 65, 66, 80, 90). As in EFD §5.2, the parent counts.
- Anything on a bank report typed as a gift: three items in 2023–2026, each a payment the filer made.
- Bank credits (801), savings activity (207, 7xx) and liabilities (5xx).
- An initial report's (10) item that the filer's bank reports list too, at the same amount within a week: all of them, in 2023–2026 (NEU-3142).
- Items 301–320 on an account's own reports (11, 12, 14): its bank reports already hold its whole spending. The same goes for card fees (319) on a deposit report (60), which never reached the bank.
- Interest and other non-contribution receipts (204, 205) are in the reported total and in no gift total.
- What a candidate paid out of pocket as a loan (331), a loan forgiven (404, 406) and a segregated fund's receipts (230). A loan forgiven was a receipt when it was lent (2024's largest, DoorDash's, are items 211), except one lent as a 331.

**Unitemized money**: items 210, 220 and 420, and a report's unitemized totals. An item 210 is a lump from many members ("Voluntary Contribution All $50 or Less"): never a contributor, never resolved.

**The cycle of an item** is its file's report year, as FEC's is its file's.

**What 2024 shows**: bank reports equal year-end receipts within $1 at 951 of 957 committees, and year-end spending at 953. Deposits less card fees (319) and refunds (305) are within 1% of year-end receipts at 836, $34,262,690 against $34,224,440 in all. ZIP is filled on 98.1% of items 201, employer on 84.7%, and on 98.5% of those of $200 or more.

**Reported totals, measured in NEU-3128** (files of 2026-12-25):

- A year-end report can begin after the account did, and then leaves out the months before it. With those months' bank reports added, receipts equal the bank's within $1 at 1,701 of 1,711 accounts in 2023 and 1,560 of 1,562 in 2024. Without them it is 1,644 and 1,535.
- A year-end report repeats its closing balance as its opening one (2,498 of 2,999), so opening cash is worked back from the closing balance.
- A bank report gives no debts, so an open year has none. Neither does a 64: its figure is for its days (one committee's last of 2025 says $0, and its year-end report $181,114).
- Two overlaps are left as filed, since only an item's free text tells them. An old account's balance on a transition-in report (15) can be paid into the new account as a receipt: 5 filers and $15,521.18 in the 2024 cycle, 5 and $10,556.95 in 2026's. A dissolution report can begin before the last year-end report ends: one filer, $2,292, in 2026's.
- A segregated fund's receipts (62) are in its reported total and in no gift table.

**An unfinished year** is judged through three months before its newest bank report. A bank reports a month within days of its end; one deposit report in ten is filed more than five weeks after its deposit, and two or three in a hundred more than three months after. Compared to the day, 2026 has 84% of committees within 1%, and 88% through August. A year-end report is compared in full.

The check was replayed week by week over both cycles, reading only the reports filed by each week. The files give an amended report's last filing date alone, so it is missing from the replay until then, which makes the replay harsher than a real run. That set two limits:

- Nothing is judged until the three-month mark reaches the cycle's first month, about the end of April. Before that at most 16 committees are left, those already dissolved, and one of them can fail a sound build.
- The overall limit is 10% until the mark reaches the end of the cycle's first year, about April of the second. A few large deposits filed late are over 1% of the little money there is: the worst week was 4.9%. From then on it is 1%, and the worst week was 0.9%.

At least 85% within 1% held in every week judged.

**Older years** are measured before they are built (§10): legislators appear in the bank-reported lists only from 2020.

## 6. Races and candidates

- **Seat calendar** (`states/ma/seats.py`): the six statewide offices every fourth year (2022, 2026), eight Governor's Council, 40 Senate and 160 House seats every cycle, and specials from `special_elections`. District names change with redistricting, so districts are vendored per map. `docs/measurements/massachusetts-seats-2024-2026.md` confirms terms and maps against the state's own sources.
- **Every other office** (mayor, city council, district attorney, sheriff, clerks, registers, county commissioner) has a race only where `ballot_flags` marks a filer for that office and district in the cycle (ADR-0016). Flags found, read from the API on 2026-12-17: county offices in every even year from 2012; statewide in 2014, 2018, 2022 and 2026; councilors in every odd year from 2017; mayors in 33 or 34 cities in each of 2021, 2023 and 2025, in 8 in 2017 and 6 in 2019.
- **Candidate of a race**: a filer whose latest report in the cycle names the office and district (`OCPF_District_Code`). `on_ballot` is true, false, or null where the state gives no flag. The legislative list ignores the flag, so it is null there, as it is in any race where nobody is marked.
- **A special beside the regular race for its seat** (NEU-3126): `special_elections` lists who ran in the special. They stand in it, unless the state's official results also list them in the regular race. One account's money cannot be split, so those stand in the regular race, as a federal candidate in both does (NEU-2319). The vendored `special_and_regular_candidates.csv` lists them. It is kept by hand and nothing checks it: until a special candidate who also files for the regular race has a row, the regular race lacks them.
- A filer whose office is not up in the cycle has a page and totals and is in no race. It is recorded as an unmatched filing, as federal ones are.
- A city's council seats are one race: the files give a councilor the city's code (`5035`, Boston) and no ward.
- `race_id` is `MA-<cycle>-<office>-<district code>[-special]`; the slug is the URL's path.

## 7. Ballot measures

Ballot measure committees reported $47.5M of receipts in 2024, more than the $35.2M every candidate and PAC deposited.

- Silver `ballot_measure(cycle, jurisdiction, measure_id, number, title, election_date)` and `ballot_measure_committee(measure_id, committee_id, side)`, `side` ∈ {support, oppose}.
- Both carry `cycle`, `source` and `jurisdiction`. `measure_id` is `MA-<cycle>-question-<number>`. The API gives a question's year and no date, so `election_date` is that year's state election (NEU-3139).
- Silver `ballot_measure_spending(cycle, source, source_record_id, jurisdiction, measure_id, side, spender_id, spender_name, payee_name, amount, date, purpose, file_num)`: one row per payment by a non-committee, with §9's `spender_id`. It is a table of its own because `independent_expenditure` is about candidates, and its money is in race and cycle totals (NEU-3139).
- The three are **state-only tables** (`CONTEXT.md`): in the dataset under `jurisdiction=<ST>/` alone, with checks marked `-- check: state`, which every state's build must pass.
- Gold `ballot_measure`, `ballot_measure_committee` and `ballot_measure_top_donor`: money for, money against, each side's committees, and its top donors and organizations. As built (NEU-3140):
  - A side **raised** what its committees' reports give as receipts, and `gold_ballot_measure_total.sql` holds it to that. A committee that has filed nothing has NULL, and so has a side whose committees have all filed nothing.
  - Receipts leave out gifts in kind, so each side and committee has an **`in_kind`** figure beside `raised`, never in it. It can be the greater: the committee for 2024's question 2 reported $950,000 and was given $15,600,360.49 in kind. Without it the top donors, who are listed with both, would add up to more than the side has. OCPF's codes for it are 401, 402, 403 and 405; another state's are to be added to `31_ballot_measure_committee.sql`. Report by report it equals OCPF's own in-kind total for every committee of 2024 and 2026, late contribution reports and forgiven loans aside, which §5 never counts (2026-12-31).
  - Others' spending is `spending`, in neither.
  - A side's 100 top donors are people, organizations and **committees** in one ranking, with a `kind`. Committees are there because they can be much of a side's money: $149,346.40 of the $337,710.15 given to those against 2026's question 3. One with no committee row in the cycle is left out, as in `race_top_committee` (§3.4).
  - A person's gifts with no donor are in that ranking too, as the kind **`contributor`**: one row per contributor key, under the name reported. No other top-donor list has them (§3.4). Without them a list can name the wrong largest giver: they were $4,516,704.23 of the $8,555,804.74 people gave to 2024's measures, the $2,500,000 against question 2 among them. One person under two spellings or ZIP codes has a row for each, and may have a donor row too. While the state's cycle has no gift with a donor, nobody is listed so (ADR-0017). `gold_ballot_measure_top_donor_amount.sql` fails when a giver of any kind who belongs in a side's 100 is missing (NEU-3458, 2026-12-31).
  - A committee's gift to another on its own side is in both their receipts, so it is in the side's total twice, and the giver is among its top donors. 2024 and 2026 have one such gift, of $5,000.
- A committee on several measures has its money shown on each page, labelled as shared, and never split or summed across measures. Its receipts have no split; OCPF does tie some of its spending and gifts in kind to one question (NEU-3141).
- Spending on a measure by non-committees is `outside_spending` type BQS, which names the question and the side itself. 2024 has four such reports on its state questions, and 2026 has 61. A regional question's is filed as a state one with no number, and is left out like a local one's (one in each cycle: $1,696.97 and $1,071.81). A report's liabilities (501) are not payments. A report gives its question's number and no year, so one dated in an odd year is about the election of the year before.
- Local questions have no page: the API lists state questions only.
- Every measure's two sides are checked against the API's own committee totals: each committee's counted receipts, year by year, to the cent. All 9 committees of 2024 and all 21 of 2026 matched on 2026-12-31. The report files are built nightly and the API answers as of now, so a committee's year is compared only where the API's cash on hand is the closing balance of its last report in the files. A description with no question number is a malformed response (§4).

## 8. Donors across jurisdictions

- One `donor_id` space, one crosswalk, the live model. The contributor key has no jurisdiction in it, so a state gift whose key is already known takes that donor at once, unless the join guard refuses it.
- **The join guard** (NEU-3450, ADR-0017; `src/fundlens/resolve/join_guard.py`), in the trial and the real run alike. A state's key joins a donor only when the donor's keys, with the ones joining it, hold at most one distinct middle initial; and a key the crosswalk does not hold only when a key the donor already had has its first name, last name and ZIP5. If a run's new keys would together leave a donor with two initials, all of them are refused. A refused key's gifts in that state carry no `donor_id`; no donor and no federal gift changes. An exact key is tested when silver is stamped, a new one when it is linked.
- **The trial.** `resolve` writes to `app.crosswalk` as it runs, and the crosswalk is published. So a state's first resolve is a trial: `fundlens resolve --jurisdiction MA --trial` links against a copy of the working file and writes its joins to `resolution/trial/jurisdiction=MA/` in R2, never to `app.crosswalk`, the working file or silver. The real run follows the check, at the threshold that passed.
- As built (NEU-3134), the trial takes `--cycle` and writes two objects to `resolution/trial/jurisdiction=MA/cycle=<c>/`, the last trial of a cycle replacing the one before:
  - `join.parquet`, one row per contributor key of the state's newest transformed build: its outcome (`exact`, `linked`, `refused` by the join guard, or `none`), what a refused key would have been (`refused_as`), its donor, the pair that joined it and whether that was with another of the state's keys rather than the donor's, and its near miss, the strongest pair with a donor it did not join.
  - `trial.json`, what the trial ran with (model, build, thresholds) and its counts, with the dollars of each outcome. It names no one.
  - The state threshold, `RESOLVE_STATE_THRESHOLD`, is the least probability at which a state's key joins a donor **or another of the state's keys**. On pairs with donors alone, a raised threshold could be got round: a key too weakly paired with a donor would still join it through a second state key.
  - A state's cities and states are put in capitals before linking, as FEC reports them. Silver keeps them as reported: 92% of Massachusetts' 2024 keys have a mixed-case city, which the model compares exactly. The real run must do the same.
  - Overrides and adjudications are not applied again. The donors that stood carry those the last resolve applied.
- **Until the check passes, a state's silver has no `donor_id`**: receipts go live without donor lists, as a build loaded before resolve always has.
- New keys are resolved incrementally against everything resolved before. No full retrain.
- **The check** (`fundlens validate --jurisdiction MA`): about 400 pairs, each a state key and a federal donor, half joined and half just under the threshold, weighted to common names and large totals. Two models each label every pair and a third settles what they do not agree on (Tom, 2026-12-29: no person labels any, as first planned), and the labels are kept in the private bucket under `resolution/labels/jurisdiction=MA/`. **The repo is public: no labelled name goes in git, a PR or Linear, only counts.** Precision is the plain share of the sample's joined pairs labelled the same person, and must be at least 95%. It is not weighted back to all joins: the sample leans to hard cases, so the true figure is likely higher. It runs on the trial, before any publish, in one sitting.
- As built (NEU-3135, and NEU-3138 for the three models), the check takes `--cycle`, and `--seed` (1 unless given):
  - A near miss is sampled only when its key joined no donor and it scored under the state threshold. One refused at or above it would not join at any threshold.
  - A pair's weight is the square root of the keys sharing its surname, times the square root of the dollars on its two sides. Each half has at most one pair a donor, so one donor's many keys are not counted as many findings.
  - The models are `JOIN_CHECK_FIRST_MODEL`, `JOIN_CHECK_SECOND_MODEL` and `JOIN_CHECK_THIRD_MODEL`, by three developers. Each is asked with adjudication's prompt and told nothing of what linkage or another model said. A verdict under 0.8 confidence, which adjudication would not apply, counts as unsure, and so does a reply that is no verdict; when more than 5% of the sample gets none from one model, the check stops without a score, since the third would be labelling alone. The third's label is final, unsure included. No label reaches `app.adjudication`, which a resolve would apply.
  - The command exits 0 only when precision is at least 95%. It prints how often the first two agreed.
  - Precision counts an unsure joined pair against the share. Its interval is Wilson's.
  - Under `resolution/labels/jurisdiction=MA/cycle=<c>/`: `sample/<id>.json`, one per trial and seed, with everything its labellers saw; `model.json`, the labels by pair and model, so a check run again on a sample asks only for what it lacks.
  - A new sample holds no state key that an earlier sample of the same state and cycle holds, in either half (NEU-3450): a rule found by reading one sample is measured on another. By key, since a pair's id changes when its donor gains or loses a key. Keys the join guard refused are in neither half.
- If it fails, the state's donors stay unpublished until the matching is better. Raising the state threshold was the first plan; Massachusetts 2024 failed at 0.95 and again at 1, exact joins alone (NEU-3438; `docs/runbooks/massachusetts.md`, *The join check* and Log). The join guard then gets one fresh sample, seed 3; if that fails too, Tom decides whether to publish the state's donors unjoined. An exact key match is in the sample too, since it is a join like any other.
- **The real run**, as built (NEU-3138), is `fundlens resolve --jurisdiction MA --cycle <c>`: the incremental resolve of v1 §6.10 on the state's newest transformed build, with its cities in capitals as in the trial.
  - It joins at `State.join_threshold`, the state threshold the sample passed at, set in `states/__init__.py`. `RESOLVE_STATE_THRESHOLD` is a trial's alone, so a setting left behind cannot loosen what is published. Without a `join_threshold` the command runs only with `--trial`.
  - A new key the join guard refuses is taken out of the working file before overrides, adjudications and the crosswalk, so it is new again at the next run. Silver is stamped from the crosswalk's rows whose donor passes the guard; a row without a donor goes to the bucket its key hashes to.
  - Overrides and confident adjudications are applied after linking, as for a federal cycle, so a verdict can join a state key that linkage left apart. `fundlens adjudicate`, run by hand, chooses among state keys too once they are in the working file.
  - `resolve --full` reads federal cycles alone and drops a state's keys from the working file. The crosswalk keeps their donors, and resolving each of the state's live cycles again puts them back. A donor the new model splits can then keep its id on the state's side, which re-points a federal key: a second `--full` settles it (`docs/runbooks/weekly.md`).
  - An override may name only keys that federal silver holds: `resolve --full` checks every entry against it and stops at one it does not find.
  - Before the publish, `compare-gold` differs in `donor`, `donor_top_recipient` and `search_entity` alone, the rows every jurisdiction shares (§3.4).
- **Massachusetts passed on 2026-12-31**, with the join guard, on seed 3: 97.5% of 200 joined pairs (94.3 to 98.9) at a state threshold of 0.95. Its donors for 2024 and 2026 were published at 0.95 the same day (NEU-3138; `docs/runbooks/massachusetts.md`, Log). 2026 had a trial for its counts and no sample of its own: 2024's pass stands for the state.
- The methodology page gives the state's figure beside DIME's, and says how each was measured.

## 9. Spending and outside spending

- Spending reuses EFD §5: the categories, payee keys and payee pages. A payee's page lists committees of every jurisdiction, with its total split by jurisdiction. The rules below were measured on 2024 ([ma-spending-2024.md](../measurements/ma-spending-2024.md), NEU-3142), which gives each pattern in full.
- **Record types counted**: §5's `operating_expenditure` row. In 2024 that is 66,766 payments and $80,396,098.90. A loan repaid is among them ($15.8M, mostly ballot question committees'), and so is a contribution to another committee: the FEC files those apart, so a page that compares the two says so.
- **Own money moved is not spending.** A bank item 311 whose wording says it went into the committee's savings, a money market account or a certificate of deposit, or to its new bank account, has `counted` false: $4,205,357 in 2024, 11.8% of bank dollars. Wording that also names a loan, gift, refund, fee or federal account stays counted. The reported total includes these moves, so a page can show less spent than reported.
- **An independent expenditure is counted once, as one.** A bank-reported committee's is in its bank items 311 and again in `outside_spending`. The bank item has `counted` false when its wording says it is one, or when it is `media`, `digital`, `mail`, `field` or `polling_research` and its amount is that of an item or a total on the committee's own IE or EC report, filed from 60 days before the payment to 30 after. A gift to an IE PAC stays counted. That finds $499,632 in the 2024 cycle, against $500,932 those committees reported. Those reports give no filer number, so `independent_expenditure` too takes the committee from a number in the spender's name, or from the name.
- **Category**, first that applies:
  1. The record type: 302 (bank fee), 303 (contribution to a committee), 310 (candidate loan repaid) and 319 (merchant fee) are `transfers_fees`.
  2. `Clarified_Purpose`, then `Description` where that places nothing. Each is read by Massachusetts' corrections (a rally is `events`, a gift to an IE PAC `transfers_fees`, a newspaper subscription `administrative`, `SEE CREDIT CARD REPORT` `credit_card`), then EFD §5.3's rules, then Massachusetts' additions.
  3. A payee named as a committee: `transfers_fees`.
  4. `other`.

  `category_source` is `purpose_rule` for the first three and `unclassified` for the last, so it takes no new value.

  The additions are Massachusetts' own, so no federal figure moves. They place 96.3% of 2024's dollars, against 85.4% for the federal rules alone, and 91.1% to 93.6% in 2023, 2025 and 2026. On 194 payments drawn from 2025 and 2026 they agreed with the label on 83% (federal: 65%); a model wrote both the rules and the labels. The rest of 2024, $3.0M, is mostly single wordings, and $0.7M of it says nothing. A separate set of categories for states was rejected: the 15 hold.
- **As built** (NEU-3143): `sql/silver/ma/12_operating_expenditure.sql`, its rules in `states/ma/spending.py`. The table is held out of the load (`CONTEXT.md`, `paths.STATE_HELD_OUT`) until NEU-3144 split a payee's total by jurisdiction, and has been read since. Where `Clarified_Purpose` is the purpose, `memo_text` keeps the `Description` it clarifies.
- **As shown** (NEU-3144):
  - A payee's page has its total by jurisdiction, a column and a bar part for each by cycle, and a list of payers for each. A payee of one jurisdiction names it beside the total. `GET /v1/payees/{payee_id}` gives `jurisdictions`, a `cycles` row per jurisdiction and cycle, and a `jurisdiction` on each payer. It reads a payer's from the committee's id, so it serves a gold loaded before `payee_top_payer` had the column.
  - A committee's page has the federal spending sections once its cycle's coverage lists `operating_expenditure`. It says that loans repaid and gifts to committees are in the total and own money moved is not. While the coverage lists `independent_expenditure` as not loaded, it says that those are not counted and not shown yet, so the sentence goes by itself with NEU-3145.
  - The counted and the uncounted payments of a bank-reported committee add up to what OCPF's site gives as its spending (`docs/runbooks/massachusetts.md`, *Spending*).
- **Payee names.** The bank's wording around a name (`POS PURCHASE`, `SQ *`, `US CARD PURCHASE`) is taken off before the key is made. **A name made only of the bank's words has no payee key**, so no page: a service, statement, maintenance, monthly, wire, inactivity or overdraft fee; a withdrawal, debit, transfer or returned check; `ONLINE`, `NA`, `ILLEGIBLE`. They vary with dates, so they are a pattern and not entries in `payee_no_page`. A bank named as itself is the payee of its fee or card bill and keeps its page: `payee_no_page` is shared with the federal payees.
- **A person paid** has no page (EFD §5.4). OCPF writes `FIRST LAST` and gives bank payments no first name apart, so EFD's comma rule reads 2,949 of 2024's 2,980 such payments as firms'. Here `payee_is_person` is true when `First_Name` is filled, or when the name has no firm's word and matches the names of OCPF's individual givers (items 201 of the cycle's two years). It reads 92% of known people as people, and 0.2% of the organizations and committees that give; firms paid were not tested.
- An IEPAC's item 315 names its candidate (`Related_CPF_ID` on all 351 in 2024) and its side. Items by other spenders name theirs by id on 1,439 of 1,629 in 2014 and on all but 4 since. None of the 6,983 items before 2014 has one. An item with no candidate id counts for its spender and in the cycle's total, and in no race; the page says so. Names are not matched to candidates.
- **A spender with no filer number**: 2,987 of the 2,990 `outside_spending` reports give none, under about 200 names. One that is a registered committee is that committee, found as above. Any other is grouped by its organization key, exactly, as payees are (ADR-0012), with the id `MA-x<first 12 hex characters of the key's SHA-256>` and a page like any non-committee spender's.
- The kinds are EFD §6's. Massachusetts has no communication cost or party coordinated kind, so those are absent, not zero.

## 10. History

2024 is built, checked and published first, then 2026, which the weekly run keeps current. 2002–2022 follow in one backfill, after a measurement of the older report types, record types and district maps. Estimated at under 10 million items in all, against federal's hundreds of millions.

## 11. Verification

| Check | How | When |
|---|---|---|
| Federal data is untouched | Rebuild federal gold on the new layout from the live builds; every table equals live gold's, the added columns aside | By hand, in the foundation's own tickets. No waiting |
| A committee's items match its reported total | Silver check: within 1% for at least 85% of the bank-reported committees with a deposit report, and within 1% over all of them. The 2024 cycle gives 89.0% and 0.06%, and 2026's 88.4% and 0.05%, judged as §5 says, which allows 10% overall until the cycle's first year is settled | Asserted by the pipeline in every build |
| An account's payments match its year-end report | Silver check: bank items 311, own money and independent expenditures among them, within $1 of the year-end report's (11) spending at 95% of accounts or more. It was 1,169 of 1,181 in 2024, 1,255 of 1,270 in 2023 and 1,243 of 1,256 in 2025 (NEU-3142). An account's year is judged once it has a year-end report and a bank report ending on or after that report's end (NEU-3143): in January the first can come before the bank's December report, and the difference is then only timing. One that reports spending and has no bank payment is judged too, so a build that lost them fails; one with neither is not | Asserted by the pipeline in every build |
| A dollar is counted once | Silver checks: no item in two tables, the payments' among them; none from a type 61 or sub-item report, and no payment from an account's own (11, 12, 14), a deposit (60) or an external activity (13) report | Asserted by the pipeline in every build |
| Measure totals | Each committee's receipts against the API's figure, to the cent, where both are as of the same report (§7) | Asserted by the pipeline in every build |
| Donor joins | §8's sample | One sitting, before the publish that joins them |
| A state failure does not stop the weekly | Run the weekly command by hand with the state's source address broken: federal publishes, the state's monitor goes down | One sitting. No waiting for a Sunday |
| Gold memory | Peak of the load that adds the state, against the 40 GiB limit. It was 36.76 GiB before the state (`docs/capacity.md`) | With the first production load |
| History | The backfill's builds and checks, and the capacity record | **Slow**: a validation ticket |

## 12. Playbook and survey

- `docs/runbooks/adding-a-state.md`: the steps Massachusetts took, the questions a first measurement must answer, the checks a state must pass, and a ticket breakdown to copy. Written from what was built, as the last ticket.
- `docs/measurements/state-survey.md`: the other 49 states and DC. For each: access, years, record ids, employer fill, amendments, offices, totals and terms, ranked into easy (batch several to a project) and hard (one each). The 2026-12-17 look at Washington, Colorado, Texas, Pennsylvania and New York starts it. It blocks nothing.

## 13. Milestones (outline; detail in Linear)

1. **M1 Foundation** — jurisdiction through paths, markers, CLI, gold, API and dataset, with federal output proved unchanged.
2. **M2 Massachusetts receipts** — 2024 and 2026: sources, silver, races, reported totals, the state section, the weekly run.
3. **M3 Donors across jurisdictions** — resolution, the 95% check, the split donor page.
4. **M4 Ballot measures** — measures, sides, pages.
5. **M5 Spending and outside spending** — spending, payees, independent and electioneering spending.
6. **M6 History and playbook** — 2002–2022, the playbook, the survey.
