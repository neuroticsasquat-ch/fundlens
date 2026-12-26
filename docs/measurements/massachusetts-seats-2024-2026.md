# Massachusetts' seats, specials and unmatched filings, 2024 and 2026

Measured for [NEU-3126](https://linear.app/neuroticsasquatch/issue/NEU-3126): which races the 2024 and
2026 cycles have, the state source each comes from, and which candidates stand in none.

| What | Value |
| --- | --- |
| Run | 2026-12-25, `fundlens seats --jurisdiction MA --report`, then `transform`, in the local `app` container, builds `20261225T220000Z` |
| OCPF's files | Bronze of 2026-12-25: year files, filers, `ballot_flags_*`, `special_elections_*` |
| Constitution | `https://malegislature.gov/Laws/Constitution`, read 2026-12-25 |
| Election results | `https://electionstats.state.ma.us` (the Secretary of the Commonwealth's), read 2026-12-25 |

## Seats the state elects

| Office | Seats | Up | Source |
| --- | --- | --- | --- |
| Governor, lieutenant governor, secretary, treasurer, attorney general, auditor | 6 | every fourth year: 2022, 2026 | Amendments, Art. LXIV §1 as Art. LXXXII replaced it, ratified 1964-11-03: "elected quadrennially" |
| Governor's Council | 8 | every cycle | The same section, "elected biennially"; M.G.L. c. 57 §2, 8 districts |
| Senate | 40 | every cycle | The same section; St. 2021 c. 82, approved 2021-11-04 |
| House | 160 | every cycle | The same section; St. 2021 c. 83, approved 2021-11-04; Amendments, Art. CI |

So 208 regular seats in 2024 and 214 in 2026.

The vendored 2022 map (`states/ma/districts.csv`) agrees with the ballots. The general elections of
2024 and of 2026 each list 160 House and 40 Senate districts, the same names as the map's once `&`,
`and` and spelled-out ordinals are read alike, and 8 Council districts. The five statewide contests
(governor and lieutenant governor are one) were held in 2022 and 2026, and none in 2024.

## Specials

OCPF's `special_elections` list, copied 2026-12-25, has four for each cycle. Its candidates stand in
the special unless the official results also list them in the same seat's regular primary or general
election. One account's money cannot be split between two races, so those stand in the regular race
(`states/ma/special_and_regular_candidates.csv`), as a federal candidate in both does (NEU-2319).

| Cycle | Seat | General election | Listed | In the regular race too | Stand in the special |
| --- | --- | --- | ---: | ---: | ---: |
| 2024 | House, 9th Suffolk | 2023-05-30 | 2 | 1 | 1 |
| 2024 | House, 10th Suffolk | 2023-05-30 | 3 | 1 | 2 |
| 2024 | Senate, Worcester and Hampshire | 2023-11-07 | 3 | 1 | 0 |
| 2024 | House, 6th Worcester | 2024-03-05 | 2 | 1 | 1 |
| 2026 | House, 6th Essex | 2025-05-13 | 3 | 2 | 1 |
| 2026 | House, 3rd Bristol | 2025-06-10 | 2 | 2 | 0 |
| 2026 | Senate, 1st Middlesex | 2026-03-03 | 4 | 3 | 1 |
| 2026 | House, 5th Essex | 2026-03-31 | 5 | 4 | 1 |

The other two candidates of the Worcester and Hampshire special name a House seat on their latest
report of 2024, so stand in that race.

## Local races

| Office | 2024 | 2026 |
| --- | ---: | ---: |
| Mayor | 33 | 34 |
| City council | 17 | 17 |
| Register of deeds | 20 | 0 |
| Clerk of courts | 13 | 0 |
| Register of probate | 2 | 13 |
| District attorney | 0 | 11 |
| County commissioner | 5 | 5 |
| County treasurer | 0 | 3 |
| Sheriff | 0 | 1 |
| Superior and Supreme Judicial Court clerks | 3 | 0 |
| **Total** | **93** | **84** |

- **Boston has no mayoral race in 2024 and one in 2026.** Its ten candidates include all four whom OCPF
  marks as on the 2025 ballot.
- **A race can be missing where OCPF marks nobody.** Nantucket voted for a register of deeds in 2024
  and a register of probate in 2026. No filer is marked for either, so neither is a race (ADR-0016).
- **Someone on a ballot can stand elsewhere.** 15 flags of 2024's and 21 of 2026's are for an office
  that is not on the filer's latest report of the cycle, such as a 2023 councilor who sought a
  House seat in 2024. They stand in the race of the latest report.

## Unmatched filings

Candidates whose latest report names an office and district with no race, which
`app.unmatched_filing` records: 194 of 2024's 1,680 candidates and 127 of 2026's 1,591.

| Office | 2024 | 2026 | Why |
| --- | ---: | ---: | --- |
| Mayor | 46 | 31 | Accounts in cities where nobody is marked: 12 in 2024, Boston's 8 among them, and 11 in 2026 |
| Statewide | 43 | 0 | Not up in 2024 |
| Sheriff | 41 | 24 | Elected in 2022; 2026 has Franklin County's alone |
| District attorney | 33 | 0 | Elected in 2022 and 2026 |
| Register of deeds | 1 | 34 | Elected in 2024; the one is Nantucket's |
| Clerk of courts | 0 | 24 | Elected in 2024 |
| Register of probate | 15 | 1 | 2024 had Hampshire and Suffolk counties' alone; 2026's one is Nantucket's |
| County treasurer | 9 | 1 | Nobody is marked in 2024, and in 2026 none in Dukes County |
| Superior and Supreme Judicial Court clerks | 0 | 7 | Elected in 2024 |
| Senate | 6 | 5 | Old accounts that name a district of the map before 2022's |
| **Total** | **194** | **127** | |

No House or Governor's Council candidate is unmatched in either cycle.
