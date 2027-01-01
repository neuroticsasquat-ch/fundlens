# Massachusetts committees' operating expenditures, 2024

Measured for [NEU-3142](https://linear.app/neuroticsasquatch/issue/NEU-3142), as
[`oppexp-2024.md`](oppexp-2024.md) was for the FEC's file: which OCPF payments count as operating
expenditures, whether any is listed twice, how well their descriptions tell what was bought, and
which payee names name no payee. It sets the rules in the
[state foundation spec](../specs/fundlens-state-foundation-first-state-project-spec.md) §5 and §9 that
NEU-3143 builds. Nothing in the pipeline changed.

People paid by campaigns are counted here and not named.

| What | Value |
| --- | --- |
| Run | 2027-01-01, in the local `app` container; code `main` at `444e701`; DuckDB 2.0.1, 4 GB, 4 threads |
| Source files | Bronze of 2026-12-31: `reports_2023`, `reports_2024`, `reports_2025`, `reports_2026`, `filers`, `outside_spending` |
| Items read | 1,061,533 in the 2024 cycle's files, 1,190,556 in 2026's |
| Record type names | `https://api.ocpf.us/search/recordTypes/B`, read 2027-01-01 |

A year below is a file's report year. 2026's files are partial. "The rules" are this document's
(`ma_rules.py`, below): the federal purpose rules, unchanged, with Massachusetts' wording added.

## Headline

- **The rules place 96.3% of 2024's counted dollars** ($77,393,143 of $80,396,099) and 87.7% of its
  payments. The federal rules alone place 85.4%, and 70.2% if they read only `Description`. The FEC's
  2024 file leaves 3.79% unplaced; this leaves 3.7%.
- **Read `Clarified_Purpose` first.** It is the committee's own wording, filled on 46,811 of 61,088
  bank payments of 2024. `Description` is often the bank's (`POS PURCHASE`). On bank payments it takes
  the federal rules from 33.2% of dollars to 72.6%. The spec did not mention it.
- **$4,205,357 of 2024's bank payments is the committee's own money, moved**: into savings or a
  certificate of deposit, or to a new bank. That is 11.8% of bank dollars, in 32 payments. It is not
  spending and is not counted.
- **A committee's independent expenditures are in its bank payments too**: $382,637 in 2024, in 25
  payments. They are `independent_expenditure` rows, so the bank's are not counted.
- **No card bill is counted twice.** Of 4,852 card charges itemized in 2024, 4 have a bank payment of
  the same amount and a like name within a week. Sub-items stay uncounted.
- **An initial report (type 10) repeats the bank's payments**: every one of its items does, in every
  year measured. Those are dropped.
- **Merchant fees (319) belong in the list** for periodic reports: their totals include them.
- **One dollar in five is a loan repaid**: $15,796,747, of it $15,147,997 by ballot question
  committees in 7 payments. It is counted, as `transfers_fees`.
- **Names of people are read as firms'.** Bank payments never give a first name apart, so the federal
  rule would give 2,949 of the 2,980 payments to people in 2024 a firm's public page. A rule on names
  finds 92% of known people and misreads 0.2% of known organizations and committees.
- **A bank keeps its page.** Nothing joins `payee_no_page.csv`: a name made only of the bank's words
  gets no payee key.

## M1. What is counted

Bank items 311 on bank reports (70, 71, 72); items 301–304, 307, 308, 310, 314, 316, 317, 319 and 320
on everyone else's periodic reports (10, 15, 36, 37, 40–52).

| Year | Payments | Dollars | Own money moved (M6) | Independent expenditures (M10) | Repeated by a type 10 (M10) | Counted payments | Counted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2023 | 64,041 | 47,896,794.45 | 3,729,214.50 | 116,995.88 | 425.98 | 63,992 | 44,050,158.09 |
| 2024 | 66,825 | 84,984,193.72 | 4,205,356.51 | 382,636.52 | 101.79 | 66,766 | 80,396,098.90 |
| 2025 | 70,884 | 54,117,069.34 | 3,339,024.56 | 79,301.88 | 0 | 70,821 | 50,698,742.90 |
| 2026 | 70,423 | 95,054,346.27 | 4,335,117.17 | 309,076.37 | 12,376.13 | 70,343 | 90,397,776.60 |

2024's counted money by kind of committee:

| Committees | Payments | Dollars |
| --- | ---: | ---: |
| Bank-reported | 61,031 | 31,144,882.17 |
| Ballot question | 1,199 | 48,084,430.24 |
| Independent expenditure PACs (administrative costs) | 411 | 342,938.69 |
| Others on periodic reports | 4,125 | 823,847.80 |

**The right items** (C1, C2, C4, C7):

- On all but one of 3,410 periodic reports, those items and 315 add up to the report's
  `Expenditures_Itemized_Total` to the cent. The exception is an external activity report (13) of
  2023, which is not counted. An IEPAC's 315s are `independent_expenditure` rows.
- Bank items 311 equal the year-end report's spending within $1 at 1,169 of 1,181 accounts in 2024,
  1,255 of 1,270 in 2023 and 1,243 of 1,256 in 2025.
- Loan repayments (304, 310) on an account's own reports (11, 12, 14) are not counted: $738,192.63 in
  2024. The account's bank reports already hold its whole spending, by the line above. A bank payment
  of the same amount within 10 days is there for 164 of the 196, $662,528.76 (C4).
- 319 on a deposit report (60) is taken from a card gift before it reaches the bank ($495,716.78 in
  2024). It stays out. On ballot question reports it was paid from the account ($24,612.21).
- 317 and 320 do not appear in 2023–2026. They stay in the list, since other years may have them.

## M2. Share placed

Percent of counted dollars.

| Year | Committees | Federal rules on `Description` | Federal rules, `Clarified_Purpose` first | The rules | The rules, % of payments |
| --- | --- | ---: | ---: | ---: | ---: |
| 2024 | Bank-reported | 33.2 | 72.6 | 91.2 | 88.2 |
| 2024 | Ballot question | 94.3 | 94.3 | 99.8 | 94.0 |
| 2024 | IEPAC | 91.2 | 91.2 | 92.8 | 88.3 |
| 2024 | Other periodic | 51.0 | 51.0 | 79.3 | 77.4 |
| **2024** | **All** | **70.2** | **85.4** | **96.3** | **87.7** |
| 2023 | All | 38.7 | 65.8 | 92.2 | 85.5 |
| 2025 | All | 29.8 | 67.5 | 91.1 | 87.0 |
| 2026 | All | 37.9 | 83.8 | 93.6 | 84.6 |

The added rules were written on 2024's purposes, so the other years are the fairer test.

**Placed is not the same as right.** Two samples were labelled by the definitions of the every-FEC-dollar spec §5.3
(`tests/fixtures/spending/ma_purpose_labels_2024_2026.csv`):

| Sample | Rows | Federal rules agree | The rules agree | The rules, % of dollars |
| --- | ---: | ---: | ---: | ---: |
| 2024's 100 largest purposes, 67% of its dollars before M1's deductions | 100 | 84 | 100 | 100.0 |
| 194 payments drawn at random from 2025 and 2026 | 194 | 126 | 161 at first, 164 now | 75.3 at first, 95.6 now |

- The first row is a training score: the rules were written with those purposes in view.
- The second is the real one: **83% of payments**. Its misses led to three fixes (`81041 IE PAC`, a
  $25,000 gift read as media; `CPF ID #`; and a bare `FEE`, which says nothing), so "now" is no longer a held-out score.
- 5 of the 194 are placed by their record type, which the federal rules do not read.
- 20 of the 194 were placed wrongly at first, and 21 by the federal rules. Most are small and name two things: `PARKING FOR
  MEETING` reads as events, not travel.
- A model set the labels, the same one that wrote the rules. Nobody else checked them. The random draw
  was 200; 6 whose purpose names a private person are left out.

## M3. What the money buys

| Category | Payments | Dollars | % | Of it, by the federal rules |
| --- | ---: | ---: | ---: | ---: |
| `transfers_fees` | 16,632 | 23,114,008 | 28.8 | 21,012,949 |
| `media` | 3,335 | 16,638,352 | 20.7 | 15,811,645 |
| `consulting` | 1,877 | 13,637,783 | 17.0 | 13,093,785 |
| `mail` | 4,871 | 5,909,666 | 7.4 | 5,484,414 |
| `events` | 11,088 | 3,660,184 | 4.6 | 1,438,989 |
| `other` | 8,245 | 3,002,956 | 3.7 | |
| `digital` | 6,850 | 2,976,307 | 3.7 | 2,778,224 |
| `field` | 752 | 2,582,783 | 3.2 | 712,660 |
| `legal_compliance` | 522 | 2,189,020 | 2.7 | 2,132,160 |
| `fundraising` | 2,203 | 1,756,545 | 2.2 | 1,732,128 |
| `polling_research` | 208 | 1,301,710 | 1.6 | 1,221,460 |
| `administrative` | 6,849 | 1,186,934 | 1.5 | 933,853 |
| `payroll` | 1,153 | 1,161,137 | 1.4 | 747,104 |
| `credit_card` | 330 | 862,340 | 1.1 | 713,733 |
| `travel` | 1,851 | 416,374 | 0.5 | 414,774 |

The 15 federal categories hold: none is missing, and no new kind of spending appears. What a
Massachusetts committee gives to another committee or a charity is an operating expenditure here, where
the FEC has separate files for it, so `transfers_fees` is large. The site should say so.

What decided it in 2024: `Clarified_Purpose` $18,887,649, `Description` $57,826,416, the record type
$368,509, the payee's name $310,569, and nothing $3,002,956.

## M4. What the federal rules leave out, and the rule for each

2024's largest, down to $26,000. Four are left out: two name a person ($77,000), and two
are more notes about sub-vendors ($57,256 over 23 payments, decided by `Description`).

| Purpose | Payments | Dollars | Rule |
| --- | ---: | ---: | --- |
| `SIGNATURE DRIVE` | 4 | 1,459,999 | signatures, petitions: `field` |
| `FOOD AND BEVERAGES FOR MEMBERS AT THE POLITICAL RALLY…` | 2 | 568,599 | a rally: `events` |
| `PRODUCTION SERVICES (SEE SUBVENDORS)` | 4 | 446,048 | production: `media` |
| `NA` | 255 | 315,973 | none; `transfers_fees` if the payee is a committee |
| `PETITION SIGNATURE GATHERING…` | 5 | 288,000 | `field` |
| `SPONSORSHIP` | 228 | 281,263 | a gift: `transfers_fees` (`EVENT SPONSORSHIP` stays `events`) |
| (blank) | 1,733 | 280,237 | none; `transfers_fees` if the payee is a committee |
| `NO SUBVENDOR REPORTING REQUIRED` | 41 | 218,834 | a note to OCPF, so `Description` decides: `consulting` |
| `2024 MA LABORERS' POLITICAL RALLY` | 1 | 144,336 | `events` |
| `SEE CREDIT CARD REPORT` | 37 | 144,188 | `credit_card` |
| `PRODUCTION AND POST-PRODUCTION PACKAGES…` | 1 | 134,000 | `media` |
| `FRAUDULENT WIRE` | 1 | 100,000 | none |
| `PUBLIC RELATIONS SERVICES…` | 5 | 75,000 | `consulting` |
| `CHECK 1420 RETURNED BY BANK` | 1 | 65,000 | `transfers_fees` |
| `CAMPAIGN MANAGER` | 35 | 64,781 | `payroll` |
| `PRODUCTION SERVICES` | 3 | 61,012 | `media` |
| `NO SUB VEND REPORT REQ` | 12 | 58,925 | `Description` decides: legal, consulting |
| `OFFICIAL PORTRAIT FEE` | 2 | 56,800 | none: no category fits |
| `CAMPAIGN MANAGEMENT` | 28 | 52,007 | `consulting` |
| A union's talks with its members | 1 | 50,000 | none |
| `REPAYMENT OF CANDIDATE LOAN`, `LOAN PAYOFF` | 9 | 84,796 | `transfers_fees` |
| `SUB VENDOR REP FILED 7/16/24`, `SEE SUB VEND REPORT FILED 7/8/24` | 2 | 80,250 | `Description` decides: `polling_research` |
| `PRODUCTION SERVICES - SHOOT FOR SEPTEMBER…` | 1 | 40,000 | `media` |
| `STAMPS` | 167 | 38,432 | `mail` |
| `VOTER ID CALLING` | 1 | 38,000 | `field` |
| `DUES` | 59 | 35,821 | `administrative` |
| `VOTE BUILDER`, `VOTEBUILDER` | 35 | 63,835 | `digital` |
| `LOBBYIST` | 5 | 34,125 | none |
| `CAMPAIGN WORK` | 36 | 34,061 | `payroll` |
| `PR SERVICES…` | 1 | 30,000 | `consulting` |
| `VOTER EDUCATION MEMBER TO MEMBER` | 1 | 30,000 | `field` |
| `CONVENTION PRODUCTION` | 2 | 59,280 | `media` |
| `SPONSOR` | 53 | 28,625 | `transfers_fees` |
| `PALM CARDS` | 32 | 27,380 | `mail` |
| `2024 MA PRIMARY` | 52 | 26,000 | a gift to a candidate: `transfers_fees` |

**What the federal rules misread**, tried before them:

| Wording | 2024 | Federal | Here |
| --- | ---: | --- | --- |
| Goods for a union's political rally | 316,928 | `fundraising` | `events` |
| A gift to an IE PAC | 67,444 | `media` | `transfers_fees` |
| A newspaper subscription | 21,412 | `media` | `administrative` |
| `ELECTRONIC PMT-WEB`, the bank's wording | 17,951 | `digital` | none |

The federal rules are not changed: no federal figure moves.

## M5. What is in the rest

$3,002,956 in 8,245 payments stays `other`.

| What it says | Payments | Dollars | Median |
| --- | ---: | ---: | ---: |
| Something else, in 2,983 wordings | 4,754 | 1,889,034 | 80 |
| Nothing, or only the bank's wording | 2,206 | 657,863 | 30 |
| Flowers, gifts, cards and citations | 951 | 241,765 | 130 |
| A fraud or a mistake | 187 | 156,843 | 37 |
| A reimbursement, without saying of what | 147 | 57,451 | 147 |

Item 307, a reimbursement's total (408 payments, $113,596), has no purpose of its own; its parts do, in
sub-items. It is in the second row. The largest of "something else" are two official portraits ($56,800), a union's talks
with its members ($50,000) and `LOBBYIST` (5 payments, $34,125).

## M6. Own money, moved

A bank reports every debit, so a move into savings or to another bank is an item 311.

| Year | Into savings | Dollars | In the year-end savings list | To a new bank account | Dollars | Same amount came back in |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2023 | 13 | 2,758,280.00 | 9, $2,758,200.00 | 23 | 970,934.50 | 17, $457,054.47 |
| 2024 | 16 | 3,919,700.59 | 14, $3,814,000.00 | 16 | 285,655.92 | 13, $284,994.98 |
| 2025 | 18 | 1,342,886.72 | 15, $1,054,915.31 | 25 | 1,996,137.84 | 21, $1,953,497.73 |
| 2026 | 16 | 2,754,592.98 | none filed yet | 31 | 1,580,524.19 | 26, $1,556,280.30 |

- The year-end report lists savings opened (720) and added to (722). Over three years the wording rule
  misses one of its payments, of $5.00.
- The wording is needed as well as the list, since an open year has no year-end report.
- "Came back" is a credit or a receipt of the same filer and amount, from 5 days before to 45 after.
- A wording that also names a loan, a gift, a refund, a fee or a federal account is never own money.
- **The cost of leaving it out:** the committee's own reported total includes these moves. The check of
  items against reported totals must add them back, and a page can show less spent than reported.

## M7. Payee names

The payee is `Clarified_Name`, else `Name`. 15,273 bank payments of 2024 have the first.

- **The bank's wording around a name** is taken off before the key is made: a prefix (`POS PURCHASE`,
  `TST*`, `SQ *`, `WT DR`, `ACH OFFSET -`) or a suffix (`US CARD PURCHASE`). It changes 6,539 payments of 2024,
  $1,423,008. `PAYPAL` or `VENMO` alone is the payee and stays. A card's city and phone stay (`MAILCHIMP ATLANTA GA`), so some firms remain split.
- **No payee at all**: 452 payments ($72,979) have no name, and 1,706 ($94,796) have only the bank's
  words: `SERVICE CHARGE`, `PAPER STATEMENT FEE`, `MONTHLY FEE FROM 01/01/2024…`, `WITHDRAWAL`,
  `ONLINE`. These get no payee key, as a row with no name does. They vary with the date, so a list of
  exact keys would never be complete.
- **Banks by name** are 2,253 payments, $310,686: fees $106,970, card bills $139,085 and anything else
  $64,632. A bank is the payee of its fee and its card's bill. `payee_no_page.csv` is one list for every
  jurisdiction, so listing `BANK OF AMERICA` or `AMALGAMATED BANK` would also remove a federal payee's page.

## M8. People paid

2024: 2,980 payments, $2,637,072, to 1,878 names.

| For | Payments | Dollars | Names |
| --- | ---: | ---: | ---: |
| `transfers_fees`: loans repaid, refunds, gifts | 801 | 812,351 | 704 |
| `consulting` | 298 | 503,750 | 101 |
| `other` | 756 | 379,013 | 536 |
| `payroll` | 274 | 305,405 | 113 |
| `field` | 94 | 160,050 | 38 |
| `digital` | 96 | 132,101 | 53 |
| The other nine | 661 | 344,401 | |

These are lower bounds: the rule misses about one person in twelve. 2023 has 2,724 payments, 2025
2,932, and 2026 3,304.

- The federal rule (every-FEC-dollar spec §5.4) takes a name with no comma for a firm's. OCPF writes people
  `FIRST LAST`, so it reads 2,949 of the 2,980 as firms, and each would have a public page.
- **The rule:** `First_Name` is filled; or the name is two to four words, none of them a firm's word, and
  either its first and last words are a pair found among OCPF's own individual givers (items 201), or its
  first is a given name there (20 surnames or more) and its last a surname there.
- **Tested** on reimbursed people (307), who always have a first name: it reads 611 of 662 in the 2024
  cycle and 520 of 574 in 2026's. On organizations and committees (202, 203, 211): 20 of 12,652 and 25 of 13,575.
- Firms paid were not tested, since OCPF marks none: a firm with no firm's word in its name can be misread.
- The names come from both years of the cycle's own files, so a person can be missed in one cycle and
  found in another. A page looks at the whole of a key's dollars.
- It decides only who has a page. The key is still `organization_key`, so ADR-0012's one normalizer holds.
- It errs toward a person: a restaurant named for someone loses its page, and its payments are still
  listed under each committee.

## M9. Periodic reports against bank reports

Only four record types say what a payment was for: bank fee (302), contribution to a committee (303),
candidate loan repaid (310) and merchant fee (319). All are `transfers_fees`. The rest say how it was
reported, so their purpose is read like a bank payment's.

| Record type | Payments | Dollars | Left in `other` |
| --- | ---: | ---: | ---: |
| 301 general expenditure | 3,473 | 31,071,318.99 | 584 |
| 304 liability repaid | 89 | 17,525,928.49 | 4 |
| 303 contribution to a committee | 520 | 321,113.10 | 0 |
| 316 IEPAC administrative | 237 | 161,427.77 | 42 |
| 307 reimbursement | 408 | 113,595.56 | 408 |
| 319 merchant fee | 102 | 24,612.21 | 0 |
| 302 bank fee | 871 | 12,301.24 | 0 |
| 310 candidate loan repaid | 2 | 10,482.69 | 0 |
| 314 | 30 | 10,436.68 | 11 |
| 308 | 3 | 0.00 | 2 |

OCPF's list does not name 307, 308, 310, 311, 314 or 317. 307 is read from its parts (351,
"Reimbursement Item"). 310 always gives a person's name and sits beside candidate loans, so it is
taken for a candidate's loan repaid; that is inferred.

A liability repaid (304) takes its own purpose: `LOAN REPAYMENT` is `transfers_fees`, and $1,460,429 of
it is strategic communication, `consulting`.

Percent of each kind of committee's dollars, 2024:

| Category | Bank | Ballot question | IEPAC | Other periodic |
| --- | ---: | ---: | ---: | ---: |
| `transfers_fees` | 23.3 | 32.0 | 62.3 | 34.8 |
| `mail` | 17.2 | 0.8 | 4.7 | 15.0 |
| `events` | 11.2 | 0.2 | 0.9 | 11.1 |
| `consulting` | 10.4 | 21.6 | 6.1 | 0.3 |
| `other` | 8.8 | 0.2 | 7.2 | 20.7 |
| `media` | 4.4 | 31.6 | 2.4 | 4.2 |
| `digital` | 5.1 | 2.7 | 3.4 | 5.4 |

## M10. Listed twice

- **Independent expenditures.** A bank-reported committee that makes one reports it again in
  `outside_spending`, which the spec had down as reports by spenders that are not registered
  committees. 8 of the 17 names there in the 2024 cycle are registered committees ($500,932 of
  $667,069), and 6 of 18 in 2026's ($407,317 of $1,833,976). Only one report gives a filer number, so they
  are found by a number in the name or by the name.

  The bank payment usually says so (`PRINTING - IE REPORT FILED 8/12/24`). One is taken for an independent expenditure
  when its wording says it is, or when it bought media, digital, mail, field work or polling and its amount is that
  of an item or a total on such a report of the same committee. A gift to an IE PAC is not one. By the amount alone,
  $200 and $500 gifts to candidates would match too.

  | Cycle | Their independent expenditures | Bank payments found |
  | --- | ---: | ---: |
  | 2024 | 500,932.22 | 35, $499,632.40 |
  | 2026 | 407,317.34 | 35, $388,378.25 |

- **Card bills and other parts** (C3). A sub-item beside a bank payment of the same filer, within a week, of the
  same amount and a like name:

  | Sub-item | 2024 | With such a payment | 2023 | With such a payment |
  | --- | ---: | ---: | ---: | ---: |
  | 354 card charge | 4,852, $1,017,304 | 4 | 4,267 | 1 |
  | 351 reimbursement item | 1,054, $251,919 | 17 | 879 | 29 |
  | 312 | 219, $475,613 | 0 | 246 | 4 |
  | 318 payroll item | 216, $446,277 | 0 | 141 | 0 |
  | 951 | 249, $981,950 | 0 | 291 | 2 |
  | 952 | 705, $28,125,227 | 0 | 256 | 0 |

  The few that match are mostly an itemization of one part, equal to its parent. The parent counts.
- **Initial reports (10)** cover days the bank also reports (C5). All their items are in the bank's: 3 in 2023, 2
  in 2024 and 18 in 2026 ($12,376.13). An item is dropped when the filer's bank reports have the same
  amount within a week. Transition-in reports (15) barely overlap: 1 item in 2023 and 2 in 2025, $552.75 in all. They are
  counted whole.
- **The same date, amount and name twice on one bank report** (C6): 651 extra rows, $432,044 in 2024. They are in the
  reports' totals, which match the year's, so they are real payments and are kept.

## For NEU-3143

1. Build from the items in M1, with `counted` false on own money moved (M6) and on independent
   expenditures (M10). Drop a type 10 item its bank reports repeat.
2. Purpose is `Clarified_Purpose`, else `Description`; classify as `category()` does below. Keep the added
   rules in Massachusetts' code, so that no federal figure moves.
3. Key the payee from the stripped name; none for the bank's words (M7). Set `payee_is_person` by M8.
4. Check bank payments against the year-end report, with both of those added back (C2).
5. Test on `tests/fixtures/spending/ma_purpose_labels_2024_2026.csv`: at least 90% of each sample's dollars, as the
   federal test asks of its set.

**Not checked:** whether a committee's `reported_total` also counts a type 10 report's days twice. At
most $12,376 is at stake in any year here.

## How to re-run

With the local stack up and the six files in local bronze, save these as files, copy `ma_rules.py` and
`measure.py` into the `app` container's `/tmp/neu3142` once `setup.py` has made it, and run each with
`docker compose exec -T app python - < <file>`. `setup.py` takes about a minute and `measure.py` 40 seconds.

`setup.py`:

```python
"""setup.py: OCPF's year files, as `inputs.register` reads them, kept in one DuckDB file."""
import pathlib, shutil, duckdb
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.states.base import Inputs
from fundlens.states.ma import inputs
from fundlens.states.ma.extract import newest_bronze
W=pathlib.Path("/tmp/neu3142"); shutil.rmtree(W,ignore_errors=True); W.mkdir()
s=R2.from_settings(get_settings())
for c in (2024,2026):
    d=W/f"b{c}"; d.mkdir()
    con=duckdb.connect(str(W/f"ma{c}.duckdb"),config={"memory_limit":"4GB","threads":4,"temp_directory":str(W/"tmp")})
    inputs.register(con,Inputs(s,c,get_settings().data_dir,d))
    con.execute("CREATE TABLE item AS SELECT * FROM ocpf_item")
    con.execute("CREATE TABLE sreport AS SELECT * FROM ocpf_spending_report")
    con.execute("CREATE TABLE sitem AS SELECT * FROM ocpf_spending_item")
    for f in [f"reports_{c-1}",f"reports_{c}","filers","outside_spending"]: print(c,f,newest_bronze(s,c,f))
    print(con.execute("select Report_Year,count(*) from ocpf_report group by 1 order by 1").fetchall(), con.execute("select count(*) from item").fetchall())
    print([r[0] for r in con.execute("describe item").fetchall()])
    con.close(); shutil.rmtree(d)
```

`ma_rules.py`, the rules:

```python
"""ma_rules.py: how a Massachusetts payment is read: its category, whether it is the committee's own
money moved, its payee's name without the bank's wording, and whether that name is a person's."""

import re

from fundlens.resolve.normalize import organization_key
from fundlens.transform.spending import normalize_purpose, purpose_category

# 1. The category.

# Tried before the federal rules: wording they misread.
BEFORE = [
    (None, r"^ELECTRONIC PMT-? ?WEB$"),
    ("credit_card", r"^SEE (CREDIT CARD|CC)\b|\bCC (PAYMENT|REPORT|BILL|STATEMENT)\b"),
    ("transfers_fees", r"\bPAC (CONTRIBUTION|DONATION)S?\b|\bIE PAC\b"),
    ("administrative", r"\bNEWS ?PAPERS? SUBSCRIPTIONS?\b"),
    ("events", r"\bRALLY\b"),
]
# Tried where the federal rules place nothing.
AFTER = [
    (
        "transfers_fees",
        r"\bLOANS?\b|\bCERTIFICATES? OF DEPOSIT\b|\bMONEY MARKET\b|\bSAVINGS\b|\bCDS?\b",
    ),
    (
        "transfers_fees",
        r"\b(ATM|TXN|MAINTENANCE|OVERDRAFT|DORMANCY|INACTIVITY|FUNDS|RETD|NSF|MONTHLY|WIRE) FEES?\b",
    ),
    (
        "transfers_fees",
        r"\bMONTHLY FEE BUSINESS\b|\bANALYSIS ACTIVITY\b|\bCHECK IMAGES\b|\bPAPER STATEMENT\b",
    ),
    (
        "transfers_fees",
        r"\bOVERDRAFT\b|\b(CHECKS?|CK|ITEM|DEPOSIT) (RETURNED|RETD|RETURN)\b|\bRETURNED (CHECK|ITEM|DEPOSIT)",
    ),
    (
        "transfers_fees",
        r"\bSPONSOR(S|SHIPS?|ED|ING)?\b|\bCHARIT(Y|ABLE)\b|\bSCHOLARSHIPS?\b|\bCOORDINATED\b",
    ),
    (
        "transfers_fees",
        r"\b(OCPF|CPF) ?(ID)? ?(#|M-)? ?\d|^#? ?\d{5}$|^(20\d\d )?(MA )?(PRIMARY|GENERAL)( ELECTION)?$",
    ),
    ("transfers_fees", r"^(STATE )?(SENATE|SENATOR|REP|REPRESENTATIVE|HOUSE|MAYOR)$"),
    (
        "field",
        r"\bSIGNATURES?\b|\bPETITIONS?\b|\bCALLING\b|\bROBO ?-?CALLS?\b|\bVOTER (ID|OUTREACH|EDUCATION)\b",
    ),
    (
        "digital",
        r"\bVOTE ?BUILDER\b|\bVAN\b|\bVOTER LISTS?\b|\bFACEBOOK\b|\bINSTAGRAM\b|\bDOMAIN\b|\bCLOUD\b",
    ),
    (
        "mail",
        r"\bPOST ?CARDS?\b|\bSTAMPS?\b|\bPALM ?CARDS?\b|\bLITERATURE\b|\bFL[IY]ERS?\b|\bDOOR ?HANGERS?\b",
    ),
    (
        "mail",
        r"\bSTICKERS?\b|\bBROCHURES?\b|\bBANNERS?\b|\b(BUSINESS|HOLIDAY|CHRISTMAS|THANK YOU) CARDS?\b|\bGRAPHICS?\b",
    ),
    ("media", r"\bPRODUCTION\b|\bPHOTO(S|GRAPHY|GRAPHER)?\b"),
    (
        "events",
        r"\bCONVENTION\b|\bDINNERS?\b|\bBREAKFAST\b|\bBRUNCH\b|\bLUNCH(EON|ES)?\b|\bFOODS?\b|\bBEVERAGES?\b",
    ),
    (
        "events",
        r"\bREFRESHMENTS?\b|\bRECEPTION\b|\bPART(Y|IES)\b|\bCELEBRATION\b|\bBANQUET\b|\bGALA\b|\bCOOK ?OUT\b",
    ),
    (
        "events",
        r"\bPARADE\b|\bTOURNAMENT\b|\bGOLF\b|\bHALL\b|\bINAUGURA\w*|\bPIZZA\b|\bMEALS?\b|\bCOFFEE\b|\bTICKETS?\b",
    ),
    ("consulting", r"\bCAMPAIGN MANAGEMENT\b|\bPUBLIC RELATIONS\b|\bPR SERVICES\b"),
    (
        "payroll",
        r"\bSTAFF(ING|ER)?\b|\bMANAGER\b|\bCAMPAIGN (WORK|WORKERS?|COORDINATOR|AIDE|ASSISTANT)\b",
    ),
    ("payroll", r"\bINTERNS?\b|\bFELLOW\b|\bBONUS\b|\bSTIPEN\b"),
    (
        "administrative",
        r"\bDUES\b|\bMEMBERSHIPS?\b|\bSTORAGE\b|\bCELL\b|\bWI-?FI\b|\bLEASE\b|\bINK\b|\bP\.?O\.? ?BOX\b|\bNEWS ?PAPERS?\b",
    ),
]
BEFORE = [(c, re.compile(p)) for c, p in BEFORE]
AFTER = [(c, re.compile(p)) for c, p in AFTER]
# The record types that are themselves a category: a bank fee, a contribution to a committee, a
# candidate loan repaid, a card processor's fee.
TYPES = {302: "transfers_fees", 303: "transfers_fees", 310: "transfers_fees", 319: "transfers_fees"}


def read(text):
    """One text's category, or None."""
    if text is None:
        return None
    t = normalize_purpose(text)
    for c, p in BEFORE:
        if p.search(t):
            return c
    if (c := purpose_category(text)) is not None:
        return c
    for c, p in AFTER:
        if p.search(t):
            return c
    return None


# A payment whose purpose says nothing, to a committee, is a contribution to it.
COMMITTEE = re.compile(r"\b(COMMITTEE|COMMITEE|CMTE|CTE)\b|COMMITTE")


def category(rt, clarified, description, payee):
    """(category, what decided it)."""
    if rt in TYPES:
        return TYPES[rt], "type"
    if (c := read(clarified)) is not None:
        return c, "clarified"
    if (c := read(description)) is not None:
        return c, "description"
    if payee and COMMITTEE.search(payee.upper()):
        return "transfers_fees", "payee"
    return "other", "unplaced"


# 2. The committee's own money, moved and not spent (bank items 311 only).
SAVE = re.compile(
    r"\b(MONEY MARKET|MMA|SAVINGS?|CDS?|COD|CERTIFICATES? (OF )?DEPOSITS?|STATEMENT CERTIFICATES?)\b"
)
MOVE = re.compile(
    r"\b(TRANSFER\w*|TRANFER|XFER|OPEN(ED|ING)?|PURCHASE|FUNDS?|FUNDING|MOVED|DEPOSITS?|DEPOSITED|REDEPOSIT)\b"
)
BARE = re.compile(r"^(TO )?(NEW )?CDS?$")
NEWB = re.compile(
    r"\b(NEW|OLD|CLOS\w+|SWITCH\w+|CHANGED)\b.*\b(BANKS?|ACCOUNTS?|ACCT)\b|\b(BANKS?|ACCOUNTS?|ACCT)\b.*\b(NEW|CLOS\w+)\b"
)
BANK2 = re.compile(
    r"\bTRANSF?ER\w*\b.*\bTO\b.*\b(BANK|TRUST|CREDIT UNION)\b|\bINTERNAL (BANK )?(ACCOUNT )?TRANSFER\b"
)
NOT = re.compile(
    r"\bLOANS?\b|\bDONAT\w*|\bCONTRIBUT\w*|\bREFUND\w*|\bFED(ERAL)?( PAC| ACCOUNT)?\b(?! CREDIT)|\bREPAY\w*|\bFEES?\b|\bCHECKS? ORDER\w*|\bNEW CHECKS?\b|\bPERSONAL\b"
)


def norm(t):
    return " ".join((t or "").upper().split())


def own(cp, d):
    a, b = norm(cp), norm(d)
    if NOT.search(a) or NOT.search(b):
        return None
    for t in (a, b):
        if BARE.match(t) or (SAVE.search(t) and MOVE.search(t)):
            return "savings"
    for t in (a, b):
        if (NEWB.search(t) and MOVE.search(t)) or BANK2.search(t):
            return "new account"
    return None


# 3. An independent expenditure, which the committee also reports as one. `reported` is whether an
# IE or EC report of this committee has an item or a total of this amount, filed from 60 days before
# the payment to 30 after.
IE = re.compile(
    r"\b(IE|(INDEPENDENT|IND\.?) EXP\w*)\b.*\b(REPORT\w*|CAMPAIGN|WORK|MAIL\w*|SPENDING|SUPPORT\w*)\b"
    r"|\bREPORTS?\b.*\b(IE|INDEPENDENT EXP\w*)\b|\bFOR IE\b|\bINDEPENDENT EXPENDITURES?:"
)
IE_KINDS = {"media", "digital", "mail", "field", "polling_research"}


def independent(cp, d, cat, reported):
    """Whether a bank payment is an independent expenditure. A gift to an IE PAC is not."""
    if cat == "transfers_fees":
        return False
    return bool(IE.search(f"{norm(cp)} | {norm(d)}")) or (reported and cat in IE_KINDS)


# 4. The payee's name.
# The bank's wording around a payee's name.
PRE = re.compile(
    r"^(WT (DR|FED\S*)|ACH (OFFSET|DEBIT|PMT|WITHDRAWAL)|BEB WT DR|POS (PURCHASE|WITHDRAWAL|DEBIT)|POINT OF SALE (WITHDRAWAL|DEBIT|PURCHASE)|(PREAUTHORIZED|EXTERNAL|ELECTRONIC|ONLINE|ATM POS|ATM) (WITHDRAWAL|DEBIT|PMT|PAYMENT)|DBT (PURCHASE|CRD)|DEBIT (CARD )?(PURCHASE|CARD)|CHECK ?CARD( PURCHASE)?|CARD PURCHASE|BILL PAYMENT|TST|SQ|SP|PY|(PAYPAL|VENMO|ZELLE( TO)?)(?=[\s\-:*]+\S))\b[\s\-:*]*"
)
POST = re.compile(
    r"[\s\-]*(( [A-Z]{2})? US CARD PURCHASE|ACH PMT|ACH WITHDRAWAL|EXTERNAL WITHDRAWAL|POS PURCHASE|US CARD PURCHAS\w*)$"
)
BANKW = re.compile(
    r"^((MONTHLY|MAINT(ENANCE)?|PAPER|STATEMENT|SERVICE|SVC|SRVC|CHARGES?|CHG|FEES?|INACTIVITY|ACCT|ACCOUNT|ACOUNT|ANALYSIS|ACTIVITY|WIRE|TRANSFERS?|XFER|WITHDRAWALS?|WITHDRAWL|WITHDRWL|DEBITS?|CREDITS?|CARD|CHECKS?|CHECKING|SAVINGS|CASH|ATM|OVERDRAFT|OD|CONSECUTIVE|DAY|IMAGES?|RETURNED|RETURN|ITEMS?|DEPOSIT(ED)?|INTL|INTERNATIONAL|FOREIGN|TXN|TRANSACTION|ASSESSED|INTERNAL|EXTERNAL|ONLINE|ELECTRONIC|PREAUTHORIZED|POS|PURCHASE|PAYMENTS?|PMT|MEMO|ADVICE|MISC(ELLANEOUS)?|NONE|NA|UNKNOWN|ILLEGIBLE|NOT|LISTED|BANK|MERCHANT|MERCH|OUTGOING|DOMESTIC|BUSINESS|DORMANT|STOP|ORDER|COUNTER|CLOSE|CLOSED|CLOSING|CLOSEOUT|NEW|OUT|OF|TO|FROM|FOR|BY|THE|AND|ON|ACH|WEB|BALANCE|MINIMUM|LOW|EXCESS|FUNDS?|REIMBURSEMENT|CUSTOMER|TELLER|PHONE|\d+|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)( |$))+$"
)


def strip(raw):
    t = " ".join((raw or "").upper().replace("*", " ").split())
    for _ in range(3):
        n = POST.sub("", PRE.sub("", t)).strip()
        if n == t:
            break
        t = n
    return t or None


def bankish(t):
    if not t:
        return True
    k = organization_key(t)
    return k is None or bool(BANKW.match(k))


# 5. Whether the name is a person's. `pairs`, `given` and `surnames` come from items 201, OCPF's own
# individual givers: (first, last) pairs, given names borne with 20 surnames or more, and surnames.
ORG = re.compile(
    r"\b(COMMITTEE|COMMITEE|COMM|CMTE|CTE|COUNCIL|MASSACHUSETTS|PARTY|PAC|CAMPAIGN|DESIGNS?|PRINTING|PRINT|MEDIA|CONSULTING|STRATEG\w*|GROUP|ASSOC\w*|COMPANY|CO|BROS|SONS|CLUB|CENTER|FOUNDATION|SCHOOL|CHURCH|RESTAURANT|CAFE|BAR|GRILL|PUB|TAVERN|PIZZA|BAKERY|MARKET|STORE|SHOP|HOTEL|INN|CATERING|PHOTO\w*|STUDIOS?|FLORIST|FLOWERS|SERVICES?|SOLUTIONS|MARKETING|COMMUNICATIONS|RESEARCH|LAW|BANK|TRUST|UNION|DONUTS|PLACE|HOUSE|ROOM|HALL|PARK|DEPOT|TOURS?|FARMS?|GOLF|FUND|HIGH|TIMES|NEWS|GLOBE|COPY|PRESS|SIGNS?|GRAPHICS|CREATIVE|LLC|INC|&|AND|THE|OF|FOR)\b"
)
TITLE = re.compile(r"\b(MR|MRS|MS|MISS|DR|JR|SR|II|III|IV|ESQ)\b\.?")


def person(name, pairs, given, surnames):
    t = TITLE.sub("", (name or "").upper())
    if ORG.search(t) or re.search(r"\d", t):
        return False
    if "," in t:
        last, *rest = t.split(",")
        t = " ".join([*rest, last])
    w = re.sub(r"[^A-Z' \-]", " ", t).split()
    if not 2 <= len(w) <= 4:
        return False
    return (w[0], w[-1]) in pairs or (w[0] in given and w[-1] in surnames)
```

`measure.py`, for M1 to M10:

```python
"""measure.py: every figure of docs/measurements/ma-spending-2024.md, from setup.py's two files."""

import collections
import re
import sys

sys.path.insert(0, "/tmp/neu3142")
import duckdb
import ma_rules as M
from duckdb.func import FunctionNullHandling as N
from fundlens.resolve import normalize
from fundlens.transform import spending



def spender_key(name):
    k = normalize.organization_key(re.sub(r"['’]", "", name or "")) or ""
    return " ".join(w for w in k.split() if w not in VARYING) or None


VARYING = set("THE OF ON AND COMMITTEE COMM POLITICAL POL ACTION PAC MASSACHUSETTS MA MASS INTL INTERNATIONAL EDUCATION ED WORKERS".split())
PERIODIC = "'10','40','15','36','37','41','42','43','44','45','46','47','48','49','50','51','52'"
TYPES = "'301','302','303','304','307','308','310','314','316','317','319','320'"

for c in (2024, 2026):
    con = duckdb.connect(f"/tmp/neu3142/ma{c}.duckdb", config={"memory_limit": "4GB", "threads": 4})
    normalize.register(con)
    spending.register(con)

    def show(title, q):
        print(f"\n-- {c} {title}")
        r = con.sql(q)
        print(" | ".join(r.columns))
        for row in r.fetchall():
            print(" | ".join("" if v is None else str(v) for v in row))

    con.execute(rf"""
    CREATE OR REPLACE TABLE pay AS
    SELECT i.Item_ID item_id, r.CPF_ID cpf, r.Report_Year::int y, r.Report_Type_ID::int t, i.Record_Type_ID::int rt,
      try_strptime(i.Date,'%m/%d/%Y')::date dt, i.Amount::decimal(14,2) a, i.First_Name fn,
      i.Clarified_Name cn, coalesce(i.Clarified_Name,i.Name) nm, i.Description d, i.Clarified_Purpose cp,
      CASE WHEN r.Report_Type_ID IN ('70','71','72') THEN 'bank' WHEN r.Report_Type_ID IN ('36','37') THEN 'iepac'
           WHEN r.Report_Type_ID::int BETWEEN 41 AND 49 THEN 'ballot' ELSE 'other periodic' END grp
    FROM item i JOIN ocpf_report r USING (Report_ID)
    WHERE (r.Report_Type_ID IN ('70','71','72') AND i.Record_Type_ID = '311')
       OR (r.Report_Type_ID IN ({PERIODIC}) AND i.Record_Type_ID IN ({TYPES}))""")
    # An initial report's item its filer's bank reports list too is the bank's (type 10).
    con.execute("""CREATE OR REPLACE TABLE twin AS SELECT item_id FROM pay p WHERE t = 10 AND EXISTS (
      SELECT 1 FROM pay b WHERE b.grp='bank' AND b.cpf=p.cpf AND b.a=p.a AND abs(date_diff('day',b.dt,p.dt)) <= 7)""")
    P = [(f.split()[0], l.split()[-1]) for f, l in con.execute("""SELECT DISTINCT upper(trim(First_Name)), upper(trim(Name))
      FROM item WHERE Record_Type_ID='201' AND trim(coalesce(First_Name,''))<>'' AND trim(coalesce(Name,''))<>''""").fetchall()]
    pairs = set(P)
    by = collections.defaultdict(set)
    for f, l in pairs:
        by[f].add(l)
    given = {f for f, s in by.items() if len(s) >= 20 and len(f) > 1}
    surnames = {l for _, l in pairs}
    is_person = lambda t: M.person(t, pairs, given, surnames)
    for name, fn, args, out in (
        ("macat", lambda rt, cp, d, nm: dict(zip("cs", M.category(rt, cp, d, nm))), ["INT", *["VARCHAR"] * 3], "STRUCT(c VARCHAR, s VARCHAR)"),
        ("own", M.own, ["VARCHAR", "VARCHAR"], "VARCHAR"),
        ("st", M.strip, ["VARCHAR"], "VARCHAR"),
        ("bankish", M.bankish, ["VARCHAR"], "BOOLEAN"),
        ("person", is_person, ["VARCHAR"], "BOOLEAN"),
    ):
        con.create_function(name, fn, args, out, null_handling=N.SPECIAL)
    con.execute("""CREATE OR REPLACE TABLE m AS
      SELECT pay.*, spending_category(NULL, coalesce(cp,d)) f, spending_category(NULL, d) fd, macat(rt,cp,d,nm) k,
        CASE WHEN grp='bank' THEN own(cp,d) END own, st(nm) s, bankish(st(nm)) bw,
        coalesce(trim(fn),'')<>'' OR (person(st(nm)) AND NOT bankish(st(nm))) per,
        organization_key(st(nm)) pk, pay.item_id IN (SELECT item_id FROM twin) tw
      FROM pay""")
    con.execute("CREATE OR REPLACE TABLE z AS SELECT * EXCLUDE (k,f,fd), k.c mc, k.s ms, f.category fc, f.source fs, fd.source fds FROM m")
    # IE and EC reports give no filer number but one, so a registered committee is found by a number in
    # the spender's name, or by the name without the words that vary.
    con.create_function("sk", spender_key, ["VARCHAR"], "VARCHAR", null_handling=N.SPECIAL)
    con.create_function("ie", M.independent, ["VARCHAR", "VARCHAR", "VARCHAR", "BOOLEAN"], "BOOLEAN", null_handling=N.SPECIAL)
    con.execute("""CREATE OR REPLACE TABLE bankfiler AS SELECT DISTINCT z.cpf, sk(f.Comm_Name) k FROM z JOIN ocpf_filer f ON f."CPF ID"=z.cpf WHERE grp='bank'""")
    con.execute(f"""CREATE OR REPLACE TABLE ierep AS WITH o AS (SELECT s.Filing_Entity who, s.Misc_Report_ID rid, try_strptime(s.Filing_Date,'%m/%d/%Y')::date fdt, i.Amount::decimal(14,2) a
        FROM sreport s JOIN sitem i ON i.Report_ID=s.Misc_Report_ID WHERE s.Report_Type IN ('IE','EC') AND year(try_strptime(s.Filing_Date,'%m/%d/%Y')) BETWEEN {c-1} AND {c})
      SELECT o.*, sum(a) OVER (PARTITION BY rid) tot, coalesce((SELECT any_value(cpf) FROM bankfiler WHERE cpf=regexp_extract(who,'\\b(\\d{{5}})\\b',1)), (SELECT any_value(cpf) FROM bankfiler WHERE k=sk(who))) cpf FROM o""")
    con.execute("""CREATE OR REPLACE TABLE z AS SELECT z.*, grp='bank' AND own IS NULL AND ie(cp,d,mc, EXISTS (SELECT 1 FROM ierep r WHERE r.cpf=z.cpf
        AND (r.a=z.a OR r.tot=z.a) AND z.a>=100 AND z.dt BETWEEN r.fdt-30 AND r.fdt+60)) ie FROM z""")
    con.execute("CREATE OR REPLACE VIEW v AS SELECT * FROM z WHERE own IS NULL AND NOT tw AND NOT ie")
    con.execute("""CREATE OR REPLACE TABLE ledger AS SELECT r.CPF_ID cpf, try_strptime(i.Date,'%m/%d/%Y')::date dt, i.Amount::decimal(14,2) a
      FROM item i JOIN ocpf_report r USING (Report_ID) WHERE Record_Type_ID IN ('720','722')""")
    con.execute("""CREATE OR REPLACE TABLE credit AS SELECT r.CPF_ID cpf, try_strptime(i.Date,'%m/%d/%Y')::date dt, i.Amount::decimal(14,2) a
      FROM item i JOIN ocpf_report r USING (Report_ID) WHERE Record_Type_ID IN ('801','203','204','205','207','211')""")
    show("M1 what is counted", "SELECT y, grp, count(*) n, sum(a) a, sum(a) FILTER (own IS NOT NULL) own, count(*) FILTER (own IS NOT NULL) own_n, sum(a) FILTER (tw) twin, count(*) FILTER (tw) twin_n, sum(a) FILTER (ie) ie, count(*) FILTER (ie) ie_n, sum(a) FILTER (own IS NULL AND NOT tw AND NOT ie) counted, count(*) FILTER (own IS NULL AND NOT tw AND NOT ie) counted_n FROM z GROUP BY ROLLUP (y,grp) HAVING y IS NOT NULL ORDER BY 1,2")
    placed = lambda col, no: f"round(100*sum(a) FILTER ({col}<>'{no}')/sum(a),1)"
    show("M2 share placed", f"""SELECT y, grp, count(*) n, sum(a) a, {placed('fds','unclassified')} fed_description, {placed('fs','unclassified')} fed_clarified, {placed('ms','unplaced')} rules,
      round(100.0*count(*) FILTER (fs<>'unclassified')/count(*),1) fed_n, round(100.0*count(*) FILTER (ms<>'unplaced')/count(*),1) rules_n FROM v GROUP BY ROLLUP (y,grp) HAVING y IS NOT NULL ORDER BY 1,2""")
    show("M3 what decided it", "SELECT y, ms, count(*) n, sum(a) a FROM v GROUP BY 1,2 ORDER BY 1,4 DESC")
    show("M6 own money", """SELECT y, own, count(*) n, sum(a) a, count(*) FILTER (l) in_ledger, sum(a) FILTER (l) in_ledger_a, count(*) FILTER (b) came_back, sum(a) FILTER (b) came_back_a FROM (SELECT z.*,
      EXISTS (SELECT 1 FROM ledger g WHERE g.cpf=z.cpf AND g.a=z.a AND abs(date_diff('day',g.dt,z.dt))<=3) l,
      EXISTS (SELECT 1 FROM credit g WHERE g.cpf=z.cpf AND g.a=z.a AND g.dt BETWEEN z.dt-5 AND z.dt+45) b FROM z WHERE grp='bank') WHERE own IS NOT NULL OR l GROUP BY 1,2 ORDER BY 1,2""")
    show("M10 independent expenditures by spender", "SELECT who, cpf, count(*) items, sum(a) a FROM ierep GROUP BY 1,2 ORDER BY a DESC")
    show("M10 reported by bank-reported committees", "SELECT count(DISTINCT who) spenders, count(DISTINCT who) FILTER (cpf IS NOT NULL) registered, sum(a) a, sum(a) FILTER (cpf IS NOT NULL) registered_a FROM ierep")
    show("M10 their bank payments", "SELECT y, mc, count(*) n, sum(a) a, max(a) largest FROM z WHERE ie GROUP BY 1,2 ORDER BY 1,4 DESC")
    show("M7 payee names", "SELECT y, count(*) n, count(*) FILTER (nm IS NULL) no_name, sum(a) FILTER (nm IS NULL) no_name_a, count(*) FILTER (bw AND nm IS NOT NULL) bank_words, sum(a) FILTER (bw AND nm IS NOT NULL) bank_words_a, count(*) FILTER (pk<>organization_key(nm)) stripped, sum(a) FILTER (pk<>organization_key(nm)) stripped_a FROM v GROUP BY 1 ORDER BY 1")
    con.create_function("po", normalize.is_payee_organization_name, ["VARCHAR"], "BOOLEAN", null_handling=N.SPECIAL)
    show("M8 people paid", "SELECT y, count(*) n, sum(a) a, count(DISTINCT pk) keys, count(*) FILTER (po(s)) read_as_firm, sum(a) FILTER (po(s)) read_as_firm_a FROM v WHERE per GROUP BY 1 ORDER BY 1")
    show("M8 known people (307)", "SELECT count(*) n, count(*) FILTER (person(fn||' '||nm)) read FROM pay WHERE rt=307")
    show("M8 known non-people (202, 203, 211, no first name)", "SELECT count(*) n, count(*) FILTER (person(Name)) read FROM item WHERE Record_Type_ID IN ('202','203','211') AND trim(coalesce(First_Name,''))=''")
    if c == 2026:
        continue
    show("M3 categories", "SELECT mc, count(*) n, sum(a) a, round(100*sum(a)/sum(sum(a)) OVER (),1) pct, sum(a) FILTER (grp='bank') bank, sum(a) FILTER (grp='ballot') ballot, sum(a) FILTER (grp IN ('iepac','other periodic')) other, sum(a) FILTER (fc=mc AND fs<>'unclassified') federal FROM v WHERE y=2024 GROUP BY 1 ORDER BY 3 DESC")
    show("M3 moved from the federal category", "SELECT fc, mc, count(*) n, sum(a) a FROM v WHERE y=2024 AND fs<>'unclassified' AND mc<>fc GROUP BY 1,2 HAVING sum(a)>1000 ORDER BY a DESC")
    show("M4 what the federal rules leave out", "SELECT left(coalesce(upper(cp),upper(d),''),60) purpose, count(*) n, sum(a) a, any_value(mc) category FROM v WHERE y=2024 AND fs='unclassified' GROUP BY 1 ORDER BY a DESC LIMIT 45")
    show("M5 the rest", r"""SELECT CASE WHEN w IN ('','NA','N/A','NONE','*','#','MISC','ILLEGIBLE','NON PROVIDED') OR regexp_matches(w,'^(POS|DBT|DEBIT|ATM|CHECK ?CARD|CHECK|PREAUTH|ACH|CCD|WIRE|EXTERNAL|PURCHASE|WITHDRAW|POINT OF|ELECTRONIC|BILL PAY|INV|MONTHLY (PAYMENT|BILL))') THEN 'no purpose, or the bank''s wording'
        WHEN regexp_matches(w,'FLOWER|FLORAL|GIFT|CONDOL|SYMPATH|WREATH|CITATION|CARDS?\b') THEN 'flowers, gifts, cards and citations' WHEN regexp_matches(w,'FRAUD|ERRON|ERROR|ACCIDENT|DUPLICATE|MISTAKE') THEN 'fraud and mistakes' WHEN regexp_matches(w,'REIMB') THEN 'a reimbursement, of what not said' ELSE 'other wording' END k,
        count(*) n, sum(a) a, count(DISTINCT w) wordings, median(a) median FROM (SELECT *, upper(trim(coalesce(cp,d,''))) w FROM v WHERE y=2024 AND ms='unplaced') GROUP BY 1 ORDER BY a DESC""")
    show("M7 names made only of the bank's words", "SELECT coalesce(pk,'(nothing left)') k, count(*) n, sum(a) a FROM v WHERE y=2024 AND bw AND nm IS NOT NULL GROUP BY 1 ORDER BY n DESC LIMIT 40")
    show("M7 banks", r"SELECT CASE mc WHEN 'transfers_fees' THEN 'fee' WHEN 'credit_card' THEN 'card bill' ELSE 'anything else' END k, count(*) n, sum(a) a FROM v WHERE y=2024 AND grp='bank' AND NOT bw AND regexp_matches(pk,'\b(BANK|CREDIT UNION|BANKFIVE|CITIZENSBANK|SAVINGS|ROCKLAND TRUST)\b') AND NOT regexp_matches(pk,'\bFOOD BANK\b') GROUP BY 1 ORDER BY a DESC")
    show("M8 people by category", "SELECT mc, count(*) n, sum(a) a, count(DISTINCT pk) keys FROM v WHERE y=2024 AND per GROUP BY 1 ORDER BY a DESC")
    show("M9 record types on periodic reports", "SELECT rt, count(*) n, sum(a) a, count(*) FILTER (ms='unplaced') unplaced FROM v WHERE y=2024 AND grp<>'bank' GROUP BY 1 ORDER BY a DESC")
    show("M9 bank against periodic", "SELECT mc, round(100*sum(a) FILTER (grp='bank')/sum(sum(a) FILTER (grp='bank')) OVER (),1) bank, round(100*sum(a) FILTER (grp='ballot')/sum(sum(a) FILTER (grp='ballot')) OVER (),1) ballot, round(100*sum(a) FILTER (grp='iepac')/sum(sum(a) FILTER (grp='iepac')) OVER (),1) iepac, round(100*sum(a) FILTER (grp='other periodic')/sum(sum(a) FILTER (grp='other periodic')) OVER (),1) other FROM v WHERE y=2024 GROUP BY 1 ORDER BY bank DESC")
    show("M9 loans", "SELECT grp, rt, count(*) n, sum(a) a FROM v WHERE y=2024 AND (rt IN (304,310) OR regexp_matches(upper(coalesce(cp,d,'')),'LOAN')) AND mc='transfers_fees' GROUP BY 1,2 ORDER BY a DESC")
```

`checks.py`, for C1 to C7:

```python
"""checks.py: whether the counted items are the right ones, and whether any payment is listed twice."""

import duckdb

ROLL = "'301','302','303','304','307','308','310','314','315','316','317','319','320'"
for c in (2024, 2026):
    con = duckdb.connect(f"/tmp/neu3142/ma{c}.duckdb", config={"memory_limit": "4GB", "threads": 4})
    con.execute("CREATE OR REPLACE TEMP MACRO usd(x) AS CAST(regexp_replace(coalesce(x,'0'),'[$,]','','g') AS DECIMAL(14,2))")
    con.execute("CREATE OR REPLACE TEMP VIEW i AS SELECT r.CPF_ID cpf, r.Report_ID rid, r.Report_Year::int y, r.Report_Type_ID::int t, Record_Type_ID::int rt, try_strptime(i.Date,'%m/%d/%Y')::date dt, i.Amount::decimal(14,2) a, upper(coalesce(i.Clarified_Name,i.Name,'')) nm FROM item i JOIN ocpf_report r USING (Report_ID)")

    def show(title, q):
        print(f"\n-- {c} {title}")
        r = con.sql(q)
        print(" | ".join(r.columns))
        for row in r.fetchall():
            print(" | ".join("" if v is None else str(v) for v in row))

    show("C1 a periodic report's items against its itemized total", f"""SELECT y, t, count(*) reports, count(*) FILTER (abs(s-tot)<=0.01) equal, count(*) FILTER (abs(s-no319-tot)<=0.01 AND no319<>0) equal_without_319, sum(no319) items_319 FROM (
      SELECT r.Report_Year::int y, r.Report_Type_ID::int t, usd(any_value(r.Expenditures_Itemized_Total)) tot, coalesce(sum(i.a) FILTER (i.rt IN ({ROLL.replace("'", '')})),0) s, coalesce(sum(i.a) FILTER (i.rt=319),0) no319
      FROM ocpf_report r LEFT JOIN i ON i.rid=r.Report_ID WHERE r.Report_Type_ID::int IN (10,13,15,36,37,40,41,42,43,44,45,46,47,48,49,50,51,52) GROUP BY r.Report_ID, 1, 2) GROUP BY 1,2 ORDER BY 1,2""")
    show("C2 bank items 311 against the year-end report's spending", """WITH b AS (SELECT cpf, y, sum(a) a FROM i WHERE t IN (70,71,72) AND rt=311 GROUP BY 1,2),
      e AS (SELECT CPF_ID cpf, Report_Year::int y, usd(Expenditures_Total) a FROM ocpf_report WHERE Report_Type_ID='11')
      SELECT y, count(*) accounts, count(*) FILTER (abs(b.a-e.a)<=1) within_1 FROM b JOIN e USING (cpf,y) GROUP BY 1 ORDER BY 1""")
    show("C3 sub-items beside a bank payment of the same filer, amount and name within 7 days", """SELECT s.y, s.rt, count(*) n, sum(s.a) a, count(*) FILTER (EXISTS (SELECT 1 FROM i b WHERE b.t IN (70,71,72) AND b.rt=311 AND b.cpf=s.cpf AND b.a=s.a AND abs(date_diff('day',b.dt,s.dt))<=7 AND jaro_winkler_similarity(b.nm,s.nm)>=0.85)) twin
      FROM i s WHERE s.rt IN (312,318,351,354,951,952) GROUP BY 1,2 ORDER BY 1,2""")
    show("C4 items 301-320 on the account's own reports (11, 12, 14)", "SELECT y, t, rt, count(*) n, sum(a) a FROM i WHERE t IN (11,12,14) AND rt BETWEEN 301 AND 320 GROUP BY 1,2,3 ORDER BY 1,2,3")
    show("C4 of them, those with a bank payment of the same filer and amount within 10 days", "SELECT s.y, count(*) n, sum(a) a, count(*) FILTER (e) twin, sum(a) FILTER (e) twin_a FROM (SELECT i.*, EXISTS (SELECT 1 FROM i b WHERE b.t IN (70,71,72) AND b.rt=311 AND b.cpf=i.cpf AND b.a=i.a AND abs(date_diff('day',b.dt,i.dt))<=10) e FROM i WHERE t IN (11,12,14) AND rt IN (304,310)) s GROUP BY 1 ORDER BY 1")
    show("C5 initial and transition-in reports' items the filer's bank reports list too", """SELECT s.y, s.t, count(*) n, sum(s.a) a, count(*) FILTER (e) twin, sum(s.a) FILTER (e) twin_a FROM (SELECT i.*, EXISTS (SELECT 1 FROM i b WHERE b.t IN (70,71,72) AND b.rt=311 AND b.cpf=i.cpf AND b.a=i.a AND abs(date_diff('day',b.dt,i.dt))<=7) e FROM i WHERE t IN (10,15) AND rt BETWEEN 301 AND 320) s GROUP BY 1,2 ORDER BY 1,2""")
    show("C6 the same date, amount and name twice on one bank report", "SELECT y, sum(k-1) extra, sum((k-1)*a) extra_a FROM (SELECT y, rid, dt, a, nm, count(*) k FROM i WHERE t IN (70,71,72) AND rt=311 GROUP BY ALL HAVING k>1) GROUP BY 1 ORDER BY 1")
    show("C7 card fees (319) by report type", "SELECT y, t, count(*) n, sum(a) a FROM i WHERE rt=319 GROUP BY 1,2 ORDER BY 1,2")
```

`score.py`, for the labelled samples:

```python
"""score.py: both rule sets against the labelled payments, a row at a time and by dollars."""

import csv
import sys

sys.path.insert(0, "/tmp/neu3142")
import ma_rules
from fundlens.transform.spending import purpose_category

rows = list(csv.DictReader(open("tests/fixtures/spending/ma_purpose_labels_2024_2026.csv")))
for sample in ("top_2024", "random_2025_2026"):
    mine = [r for r in rows if r["sample"] == sample]
    total = sum(float(r["dollars"]) for r in mine)
    for name, read in (
        ("federal", lambda cp, d, rt: purpose_category(cp or d) or "other"),
        ("rules", lambda cp, d, rt: ma_rules.category(rt, cp, d, None)[0]),
    ):
        hit = wrong = 0
        dollars = 0.0
        for r in mine:
            got = read(r["clarified_purpose"] or None, r["description"] or None, int(r["record_type"]))
            hit += got == r["spending_category"]
            dollars += float(r["dollars"]) * (got == r["spending_category"])
            wrong += got not in (r["spending_category"], "other")
        print(sample, name, f"{hit} of {len(mine)} agree, {100 * dollars / total:.1f}% of dollars, {wrong} placed wrong")
```
