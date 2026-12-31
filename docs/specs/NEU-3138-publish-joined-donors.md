# NEU-3138 — Publish Massachusetts' joined donors

**Ticket:** [NEU-3138](https://linear.app/neuroticsasquatch/issue/NEU-3138) · **Project:** P-NEU-141 "fundlens: state foundation + first state" · **Milestone:** M3 Donors across jurisdictions · **Parent:** NEU-3112
**Read with:** `docs/specs/fundlens-state-foundation-first-state-project-spec.md` §3.4, §3.5, §3.6, §8 · ADR-0017 · `docs/specs/NEU-3450-join-guard.md` · `docs/runbooks/massachusetts.md` (*Donors*, *The trial of donors*, *The join check*, *Rolling back*, Log 2026-12-31) · `CONTEXT.md` (**Gift size**, amended at planning; **Join guard**, **State threshold**, **Trial**)
**Blocked by:** nothing open. **Blocks:** NEU-3141, NEU-3150, NEU-3151.

Planned 2026-12-31 with Tom. `/implementit NEU-3138` produces **PR 1**. PR 1 is merged only on the day of the publish, which is not a Sunday and not within 5 hours of one. `/finishit NEU-3138` then runs the runbook's *Donors* section on vm-01 with Tom's approval, and opens **PR 2**.

## 1. What and why

The join check passed on 2026-12-31: Massachusetts 2024, seed 3, 195 of 200 joined pairs one person, 97.5% (94.3 to 98.9), at a state threshold of 0.95 with the join guard (NEU-3450). The real resolve, the weekly wiring and the methodology page's slot were built by PR #389. What is left is to settle what gold counts when some gifts have no donor, set the threshold, publish, and say so on the site and in the dataset.

## 2. Milestone contracts this honours

- One `donor_id` space and one crosswalk. Nothing here gives a refused key a donor.
- No state join reached `app.crosswalk`, silver, the site or the dataset before the check passed. It has passed; PR 1 is the first change that lets one through.
- Labelled pairs stay in the private bucket. Only counts go in git, PRs and Linear.
- `gold.donor_jurisdiction` holds the split; `donor.total_all_cycles` is its sum. Unchanged.

## 3. Decisions (Tom, 2026-12-31)

| Question | Decision | Rejected |
| --- | --- | --- |
| Contributor count and gift sizes when the guard leaves gifts without a donor | **Count by key.** A gift with no `donor_id` counts under its contributor key: one key, one contributor, sized by that key's net gifts to the candidate. | Leaving both off every Massachusetts candidate for good; a count of donors alone with a sixth "no donor" bucket. |
| 2026, which had no trial and no check | **A trial for counts, no check.** 2024's pass stands for the state. | Publishing 2026 blind; a join check of its own (the guard's one fresh sample is used). |
| Older cycles' stamps going stale as donors change | **Follow-up ticket NEU-3451**, blocking NEU-3151. Not built here. | Building the weekly restamp in this ticket; accepting the drift. |
| The slow last step (D5) | **The weekly command by hand in the same sitting**, after the publish. | A snapshot alone with a validation ticket for Sunday's run; waiting for the next UTC day. |
| PRs | **Two**, as NEU-3450. | One PR, which would put the methodology figure live about two hours before the donors. |
| The ticket's description | Rewritten in Linear to match this spec. | |

## 4. PR 1: gold, the threshold, the dataset docs, the runbook

### 4.1 Gold counts by key

In about 12% of 2024's keys and 23% of its dollars (Log, 2026-12-31: 24,953 refused keys and 91 of new donors with several initials, of 214,842; $14.6M of $64.5M) a Massachusetts gift has no `donor_id`. Today `sql/gold/01_candidate_cycle.sql` calls a cycle resolved only when every gift has one, so one refused gift takes `contributor_count` and the five gift-size buckets off every Massachusetts candidate.

**A contributor of a candidate** is a donor, or, for a gift with no donor, its contributor key. In SQL the identity is the pair `(donor_id, CASE WHEN donor_id IS NULL THEN contributor_key END)`; spell it once and use it in both files. *As built:* the no-donor half is a temp table, `donorless_contributor` in `01_candidate_cycle.sql`, that both files add to the donors: the same counts, without reading any federal row's key.

- `01_candidate_cycle.sql`
  - `money.contributor_count` counts distinct contributors, not distinct `donor_id`.
  - `resolved`: a federal cycle as now (every gift has a donor). A state's cycle is resolved when **any** of its gifts has a `donor_id`: before its first real resolve none has, and after it every key the guard did not refuse has. Keep `coalesce(resolved.resolved, true)` for a cycle with no contributions.
  - Rewrite the comment on `contributor_count`: it now says the count is NULL for a guarded state.
- `20_candidate_gift_size.sql`
  - `gift_size` groups by cycle, candidate and contributor, and drops `donor_id IS NOT NULL`. The outer `WHERE candidate_cycle.contributor_count IS NOT NULL` still keeps an unresolved cycle out. The column `donors` keeps its name and counts contributors.
- `sql/checks/gold_candidate_gift_size_total.sql` is unchanged and must pass for Massachusetts: the buckets add up to `total_individual` because no counted gift is now left out.
- A federal cycle is unchanged: every federal gift has a donor, so the pair is the donor. `compare-gold` compares federal rows alone and must report `candidate_cycle` and `candidate_gift_size` equal.
- **Check before relying on it:** that no Massachusetts `silver.contribution` row counted in `total_individual` has a NULL `contributor_key` (the key is four values joined by `|`, so it should never be). A NULL key would drop its gift from the buckets and fail the check; if one exists, say so and stop.

A refused person with two spellings is counted twice and may sit in a lower bucket. That is the known cost; §5.1 says it on the methodology page.

Top-donor tables (`12` to `15`) and `10_donor.sql` already read `donor_id IS NOT NULL` and are unchanged: a gift with no donor is in no donor's total and no top-donor list.

Also in PR 1: `api/schemas.py`'s comment on `contributor_count` ("None until M3 resolves donors"), the comment above the gift-size section in `frontend/src/pages/CandidatePage.tsx`, and `CONTEXT.md` **Gift size** (already amended at planning, uncommitted).

### 4.2 The threshold

`STATES["MA"]` in `src/fundlens/states/__init__.py` gains `join_threshold=0.95`, with a comment naming the sample (`7083e97ecb34`, seed 3, 2026-12-31). From the deploy of PR 1:

- `fundlens resolve --jurisdiction MA --cycle <c>` runs for real;
- the weekly run's Massachusetts steps include resolve (`cli.py`, `_steps`).

So an unpublished PR 1 on a Sunday would resolve and publish 2026 alone. **Merge PR 1 only on the day of the publish.** If the publish cannot finish that day, turn the schedule off (`weekly.md` → *Facts*) before Sunday 03:00 UTC. Reverting PR 1 is enough only before D2, which stamps the live builds.

Tests that assert Massachusetts has no `join_threshold`, or that `resolve` refuses it without `--trial`, need a test-only state or a patched registry instead.

### 4.3 Dataset docs

The dataset's docs reach the public bucket only with a snapshot, and D5's snapshot is taken from PR 1's image. So `docs/dataset/CHANGELOG.md` and `docs/dataset/README.md` change in PR 1.

Start from the publish text saved on 2026-12-29 (`NEU-3138-publish-docs.patch`, kept outside the repo), **but its text predates the join guard and is wrong where it says every gift has a donor.** Correct it:

- CHANGELOG, dated by PR 1's merge: `contribution.donor_id` is filled in Massachusetts' files for most gifts and stays null where the join guard refused the giver a donor; `donor.total_all_cycles` counts Massachusetts giving and `total_federal` does not; `donor` and `crosswalk` gain rows for donors and keys seen only in Massachusetts, and a refused new key is in neither; no federal `contribution` row changes; the state's `contribution` files are now up to 256 a cycle, a row with no donor in the file its key hashes to.
- README, *Massachusetts*: `donor_id` is null where the join guard refused the giver, and in every row of a snapshot from before the change.

The dataset holds no `candidate_cycle`, so §4.1 needs no entry.

### 4.4 The runbook (`docs/runbooks/massachusetts.md`, *Donors*)

- Remove **Settle first**; say instead what gold now counts.
- **D1** gains the 2026 trial, after the threshold check and before D2 (after the real resolve the keys that joined are exact, so a trial no longer says what linkage did):
  `f resolve --jurisdiction MA --cycle 2026 --trial`, with the expected lines of *The trial of donors* and `state threshold 0.95` (from `join_threshold`; no `RESOLVE_STATE_THRESHOLD`). Record keys and dollars joined and refused. **Stop and ask Tom** if no key joined, or if the refused keys are more than half of the keys that would have joined (2024: 31.8%). It needs about 14 GB free for the copy of the working file, inside D1's 150 GiB.
- **D3**: the expectation stands (`donor`, `donor_top_recipient` and `search_entity` alone differ). Add the two receipts of §4.1 for one Massachusetts candidate of 2024 from staged gold: `contributor_count` is not NULL, and the five buckets add up to `total_individual`.
- **D4**, browser steps: add "the governor's 2026 candidate page shows gift sizes", and read the contributor count from the API, since no page shows it (found while implementing). Move the methodology step to after PR 2.
- **D5** runs **the same day**, after D4, when `fundlens dataset --snapshot` has not been run that UTC day (the weekly command would print `already took snapshot` and the public files would predate the publish; then D5 waits for the next UTC day that is not a Sunday, which is the one case where it does). Replace "On the next UTC day…" accordingly. The sitting is about 3 hours: finish before Saturday 22:00 UTC.
- *Rolling back* → *The donors are wrong*: unchanged.

### 4.5 Tests, in the pre-commit hook

In `tests/integration/test_state_gold.py` (and the fixture it shares; build the state once per module):

| Case | Asserts |
| --- | --- |
| A state cycle with donors on some gifts and none on others | `contributor_count` = donors + distinct keys without a donor; five buckets present, adding up to `total_individual`; a no-donor key with two gifts is one contributor in the bucket of their sum |
| A state cycle loaded before resolve (no `donor_id` at all) | `contributor_count` NULL, no itemized buckets, as today |
| The federal fixture | `expected.yaml`'s counts and buckets unchanged |
| The gold checks | `gold_candidate_gift_size_total` passes on the mixed state fixture |
| The registry | Massachusetts' `join_threshold` is 0.95, and the weekly run's state steps include `resolve` |

`task test:` only the touched files while iterating; the hook runs the suite once at the commit. Read its slowest-tests list afterwards.

## 5. The run (`/finishit`), and PR 2

After PR 1 is deployed to the worker and the API, on vm-01, each command approved by Tom: the runbook's D1 to D5 as §4.4 leaves them.

### 5.1 PR 2, after D5

- `frontend/src/domain/joinChecks.ts`: `{ state: "MA", precision: 0.975, pairs: 200 }`.
- `frontend/src/content/methodology.md`, from the saved patch, corrected for the guard:
  - *Donors* under Massachusetts: how a gift is given a donor; that a giver is joined only to a donor that looks like one person (one middle initial; for a new spelling, the same first name, last name and ZIP code), and otherwise their Massachusetts gifts carry no donor, appear in no donor's total or top-donor list, and count as one contributor per spelling in a candidate's contributor count and gift sizes; that the sample was 2024's and labelled by language models, no person.
  - Remove **Donors** from *What is not covered*.
- The runbook's Log entry, counts only: PR 1's SHA; 2026's trial (keys and dollars by outcome); each cycle's resolve lines (new keys, refused, new donors, re-pointed); the load's time and peak; `compare-gold`'s three differing tables; `gold.donor_jurisdiction`'s rows and dollars by jurisdiction; the snapshot's date and each cycle's rows with and without a `donor_id`; anything that did not go as written.
- `docs/capacity.md`: D3's load, and the weekly run's time.
- Project spec §8 and ADR-0017: a dated line that Massachusetts is published at 0.95, and gold's count by key (§3.4 of the project spec).

After PR 2 deploys: `https://fundlens.org/methodology` shows 97.5% of 200 pairs beside DIME's figure.

## 6. Acceptance criteria and how each is verified

Every one is checked in the publish sitting or by the hook. The one check that could wait, D5, was weighed against a snapshot by hand plus Sunday's scheduled run; Tom chose the weekly command by hand, the same day.

| Criterion | Verified by |
| --- | --- |
| A Massachusetts candidate has a contributor count and gift sizes that add up to `total_individual`, counting a no-donor gift under its key | §4.5's tests; D3's two receipts on staged gold; D4's candidate page |
| Federal gold is unchanged | `compare-gold` in D3: only `donor`, `donor_top_recipient`, `search_entity` differ |
| Massachusetts resolves at 0.95 | D1's `join threshold 0.95`; D2's `state threshold 0.95` for 2024 and 2026 |
| 2026's joins look like 2024's | D1's trial counts in the Log; under the stop rule of §4.4 |
| A donor with gifts in both jurisdictions shows the split on fundlens.org | D4: one of the three pages its query prints, in a private window |
| `/ma` pages have top donors and no longer list donors as not loaded | D4: `/ma/2026/statewide/governor`, `/ma/2024`; `states` |
| The dataset's Massachusetts files carry `donor_id` | D5: `check_dataset.py`, each cycle's rows with a `donor_id` above 0 and under its rows |
| The weekly command resolves new Massachusetts keys | D5: `MA 2026: build …`, `state threshold 0.95`, `… new contributor keys of …`, no `MA: failed`, `exit=0` |
| The methodology page gives the figure and its sample size beside DIME's | After PR 2: the page in a browser |
| The Log has the run | PR 2's diff |
| No name or contributor key is in the repo, the PRs or Linear | Invented names in fixtures; review of both diffs |

## 7. Out of scope

- **Restamping older cycles weekly: NEU-3451.** Until it lands, 2024's gifts keep the donor they were stamped with when a donor later turns unclean; nothing is stale on publish day.
- Cycles before 2024 (NEU-3148, NEU-3151): they join at 0.95.
- A second join check, another seed, any change to the guard, the model, re-clustering or federal donors (NEU-3447, NEU-3448, NEU-3449 are optional federal work).
- Ballot question pages (NEU-3141) and the playbook (NEU-3150).

No validation ticket: nothing here waits on a schedule.

## 8. Risks

- **It cannot be fully undone.** `publish --rollback` takes the donors off the site; the keys stay in `app.crosswalk`.
- **PR 1 merged, publish not finished.** §4.2: schedule off before Sunday; a revert is enough only before D2.
- **Peak memory.** The 2024 trial peaked at 27.96 GiB; D3's load has `OVER 38, STOP`. Two more gold aggregates group by key for a state's no-donor gifts, a small share of rows.
- **Relinking refused keys weekly.** Each weekly run links 2026's refused new keys again. D5's time against the last weekly run's shows the cost; record it in `capacity.md`.
- **Counts by key overcount** a refused person with several spellings. Said on the methodology page.
- **Labels by models only**, and the interval starts at 94.3%: a true figure a little under 95% is not ruled out (ADR-0017, Log).
