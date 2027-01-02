# NEU-3143 — Build Massachusetts operating expenditures

**Ticket:** [NEU-3143](https://linear.app/neuroticsasquatch/issue/NEU-3143) · **Project:** P-NEU-141 "fundlens: state foundation + first state" · **Milestone:** M5 Spending and outside spending · **Parent:** NEU-3114
**Read with:** `docs/specs/fundlens-state-foundation-first-state-project-spec.md` §5, §9, §11 · `docs/measurements/ma-spending-2024.md` (NEU-3142; its *For NEU-3143* and `ma_rules.py`) · `docs/specs/fundlens-every-fec-dollar-project-spec.md` §5 · ADR-0012 · `CONTEXT.md` (**Own money moved**, **Held-out table**, added at planning; **Sub-item**, **Payee**, **Payee key**)
**Blocked by:** NEU-3125, NEU-3142 (both merged). **Blocks:** NEU-3144, NEU-3148.

Planned 2027-01-02 with Tom. One PR. No production step and no `/finishit`.

## 1. What and why

Massachusetts' payments are in bronze and in no silver table: $80.4M counted in 2024's files alone. This ticket writes them to the canonical `operating_expenditure`, by the rules NEU-3142 measured, and asserts in every build that they are the right items.

Nothing a reader sees changes here. The table is built, checked and uploaded each week, and **held out of the load** until NEU-3144 (§6).

## 2. Contracts this honours

- The federal silver table, its 15 categories, `payee_key` and `category_source`'s three values are reused unchanged (M5; EFD §5).
- No federal figure moves: `transform/spending.py`'s rules and `fec/payee_no_page.csv` are not edited. Massachusetts' wording lives in Massachusetts' package.
- A dollar is counted once (§5, §11): no sub-item, no item in two tables.
- People paid are counted, never named, in the PR and in tests. Fixture names are invented.

## 3. The model: `sql/silver/ma/12_operating_expenditure.sql`

### 3.1 Rows

One row per item, from `ocpf_item` joined to `ocpf_report`:

- record type 311 on a bank report (70, 71, 72);
- record types 301, 302, 303, 304, 307, 308, 310, 314, 316, 317, 319, 320 on a periodic report (10, 15, 36, 37, 40 to 52).

Left out, never read:

- sub-items (312, 318, 351, 354, 951, 952) and the reports that hold only them (63, 65, 66, 80, 90). So `parent_source_record_id` is NULL on every row: unlike the federal table, a card bill's parts are not kept beside it;
- items 301 to 320 on an account's own reports (11, 12, 14), 319 on a deposit report (60), and everything on 13 and 61;
- 315, which is NEU-3145's `independent_expenditure`;
- an initial report's (10) item whose filer's bank reports hold a 311 of the same amount dated within 7 days: dropped, not kept uncounted.

### 3.2 `counted`

True, except:

1. **Own money moved** (bank 311 only): `own()` of the measurement's `ma_rules.py` over `Clarified_Purpose` and `Description`. Wording that also names a loan, gift, refund, fee or federal account stays counted.
2. **An independent expenditure** (bank 311 only, not own money): its wording says so (`IE`), or its category is `media`, `digital`, `mail`, `field` or `polling_research`, its amount is at least $100, and the same committee has an IE or EC report in `ocpf_spending_report` with an item or a report total of that amount, filed from 60 days before the payment to 30 after (the payment's date `BETWEEN` the filing date − 30 and + 60, as measured). A `transfers_fees` row is never one.

The committee of an `outside_spending` report is found by a five-digit number in `Filing_Entity` that is a bank-reported filer's, else by the name with its varying words removed (`spender_key`). Build this as a temp table, `spender_committee`, in this model: NEU-3145 reads the same lookup for `independent_expenditure`, so its model file must sort after this one (the federal number, 10, would run before it).

Decided with Tom: the rule is built here, though `independent_expenditure` for Massachusetts is NEU-3145. About $0.5M of the 2024 cycle is in no total in between. It shows nowhere, since spending is held out of the load. Rejected: leaving them counted until NEU-3145, which would have that ticket change a table this one shipped.

### 3.3 Columns

| Column | Value |
|---|---|
| `cycle`, `source`, `jurisdiction` | `{cycle}`, `ocpf`, `{jurisdiction}` |
| `source_record_id` | `Item_ID` as UBIGINT |
| `committee_id` | `MA-<CPF_ID>` |
| `candidate_id` | `raises_for` (04_contribution.sql) |
| `payee_name` | `Clarified_Name`, else `Name`, with `First_Name` before it where filled; as reported, the bank's wording included |
| `payee_key` | `organization_key` of the name with the bank's wording stripped (`strip()`); NULL when nothing is left or only the bank's words are (`bankish()`) |
| `payee_city`, `payee_state`, `payee_zip` | `City`, `State`, `Zip` |
| `payee_is_person` | `First_Name` filled, or the stripped name passes `person()` and is not the bank's words |
| `amount`, `date` | `Amount` as DECIMAL(14,2); `Date`, NULL if malformed |
| `purpose` | `Clarified_Purpose`, else `Description` |
| `memo_text` | `Description` where `Clarified_Purpose` was the purpose, else NULL |
| `spending_category`, `category_source` | §3.4 |
| `report_type` | `Report_Type_ID` |
| `amendment_indicator` | `A` or `N`, as `contribution` |
| `file_num` | `Report_ID` as BIGINT |
| `is_in_kind` | false |
| `counted` | §3.2 |
| `fec_category`, `election_code`, `memo_code`, `entity_type`, `tran_id`, `back_ref_tran_id`, `parent_source_record_id`, `image_num` | NULL |

The record type is not kept (decided with Tom): the four that matter decide the category. Rejected: a new `transaction_type` column, a schema change to every federal file for one state's code.

`person()` needs the cycle's individual givers: (first, last) pairs from items 201 of both year files, given names borne with 20 surnames or more, and surnames. Build them as temp tables and join in SQL; the Python function only splits a name into its first and last words, or returns NULL for a firm's word, a digit or a word count outside 2 to 4.

### 3.4 Category

First that applies, as project spec §9 and `ma_rules.category()`:

1. record type 302, 303, 310, 319: `transfers_fees`;
2. `Clarified_Purpose`, then `Description` where that places nothing, each read by `BEFORE`, then `transform.spending.purpose_category`, then `AFTER`;
3. a payee named as a committee: `transfers_fees`;
4. `other`.

`category_source` is `purpose_rule` for 1 to 3, `unclassified` for 4.

### 3.5 Where the rules live

`src/fundlens/states/ma/spending.py`: the measurement's `ma_rules.py`, typed for pyright strict, with its patterns unchanged. Its `register(con)` makes the DuckDB functions, called from `states/ma/inputs.register`. Each is asked once per distinct input, as the federal model does. A pattern changed here is a measured change: the score test (§5) says what it moved.

## 4. Checks, in `sql/checks/ma/`

| Check | Fails when |
|---|---|
| `silver_spending_source.sql` | an `operating_expenditure` row is a sub-item (312, 318, 351, 354, 951, 952), or is on a report of type 11, 12, 13, 14, 60, 61, 63, 65, 66, 80 or 90 |
| `silver_item_counted_once.sql` (replaces `silver_receipt_counted_once.sql`) | an item is in two of `contribution`, `committee_transfer`, `organization_receipt`, `operating_expenditure` |
| `silver_spending_year_end.sql` | fewer than 95% of judged account-years have bank 311s, counted or not, within $1 of the year-end report's (11) `Expenditures_Total` |

The year-end check judges an account's year only when it has a year-end report **and a bank report ending on or after that report's end date** (decided with Tom). In January a year-end report can be filed before the bank's December report, and the difference is then only timing. An account with no reported spending and no payment is not judged either: 1 in 7 are such, they always agree, and they would let 5.8% of the rest be wrong. A year with no judged account passes. Rejected: no guard, which risks failing the state's weekly build each January; and replaying January week by week first, more work for a rule that is cheap either way.

The shared `silver_operating_expenditure_*` checks run for a state already. `_no_contribution` compares ids with `independent_expenditure`, empty for Massachusetts until NEU-3145.

## 5. Tests

- **Fixture** (`tests/fixtures/ocpf/`): add a bank payment with a clarified payee and purpose; one with no name; a withdrawal (`WITHDRAWAL`, no key); a card bill (311) with its charges (354) on a credit card report (80); a move into savings; a payment worded as an independent expenditure; a periodic report's 301, 303 and 319; an initial report's item its bank report repeats; and a year-end report whose spending equals the account's bank payments. `tests/integration/test_transform_ma.py` asserts each row's `counted`, key, category and person flag, and that the card's charges are absent.
- **Checks** (`tests/unit/test_ma_checks.py`): each of §4's three fails on a hand-made row and passes without it, the year-end guard included.
- **Rules** (`tests/unit/test_ma_spending.py`): each function on a few cases from the measurement.
- **Score**: on `tests/fixtures/spending/ma_purpose_labels_2024_2026.csv`, the rules agree with the label on at least 90% of each sample's dollars, as the federal test asks of its set. The test lists the misses.
- **Load**: a Massachusetts build that holds the table loads as if it had no rows of it (§6).

Share the transformed fixture through the existing module-scoped fixture; do not transform again per test.

## 6. Held out of the load

Decided with Tom. `load.gold._require_inputs` reads any table a state's transform wrote, and gold's spending and payee models already read every jurisdiction. Without a gate, the first weekly run after merge would add Massachusetts dollars to federal payee totals before NEU-3144 splits them by jurisdiction.

- `paths.STATE_HELD_OUT: frozenset[SilverTable] = frozenset({"operating_expenditure"})`, read as `paths.STATE_HELD_OUT` so a test can replace it. For a state's build, `_require_inputs` skips a table in it, logging that it did.
- The API's itemized reader (`api/itemized.py`) opens a state's partition itself, not through gold, so it reads the same set: a state's page of a held-out table is empty. Found while building; without it `/v1/committees/{id}/expenditures` would list the payments from the first weekly run.
- The dataset and `/v1/states` coverage take a state's tables from what the load read, so neither lists it. Gold, every other API route and the site are unchanged.
- NEU-3144 empties the set, fills gold, rebuilds, publishes and writes the CHANGELOG entry.

Rejected: letting it flow, which overlaps NEU-3144 and muddies its `compare-gold`; gating gold alone, which needs the dataset to stop reading its table list from the load.

## 7. Verification

| Criterion | How | When |
|---|---|---|
| Silver checks fail on a sub-item row, an item in two tables and a spending difference | §5's check tests | pre-commit hook |
| The fixture covers a clarified payee, no name, a withdrawal, a card bill with its parts | §5's fixture test | pre-commit hook |
| 2024 places the measured share | `task` transform of MA 2024 from current local bronze: every check passes; placed share of counted dollars is 96.3% within a point; counted rows and dollars within 1% of 66,766 and $80,396,098.90 (files are rebuilt nightly); own money and independent expenditures not counted are reported. Figures in the PR | one sitting, local |
| 2026 builds | the same for MA 2026, the cycle the weekly run builds: every check passes; figures in the PR | one sitting, local |
| The load leaves it out | §5's load test | pre-commit hook |
| The year-end guard changes little | 2023, 2024 and 2025 judged accounts against the measurement's 1,255 of 1,270, 1,169 of 1,181 and 1,243 of 1,256, in the PR | with the hand transforms |

Nothing waits. The first production build is the next weekly run; a failure keeps the state's live build and trips `KUMA_PUSH_STATE_MA` (project spec §3.5). Rejected: a hand transform on the worker after deploy, which leaves a new transformed build there that the runbook has no step for.

Cap the local transforms' memory and threads from the start (`Limits`), as the measurement did: 4 GB and 4 threads were enough.

## 8. Docs in this PR

- Project spec §9 and §11: the held-out table, the year-end guard, `memo_text`.
- `docs/dataset/schema/operating_expenditure.json`: descriptions that say what a state's row holds (`counted` false for own money moved and a committee's independent expenditure; `memo_text`; no sub-items). No column changes, so no CHANGELOG entry here.
- `states/ma/inputs.py`'s module docstring: the new functions.

## 9. Out of scope

- Gold, the API, pages, coverage, the dataset snapshot and its CHANGELOG entry: NEU-3144.
- `independent_expenditure` and `electioneering_communication`, and the check that no item is in both that table and this one: NEU-3145. NEU-3144 should not publish spending before NEU-3145 is built, or its pages must say a committee's independent expenditures are not shown yet.
- 2002 to 2022: NEU-3148.
- Whether `reported_total` counts an initial report's days twice (at most $12,376 in any year measured): not checked, as the measurement says.
- Splitting firms a card's city leaves apart (`MAILCHIMP ATLANTA GA`): payees are not resolved (ADR-0012).
