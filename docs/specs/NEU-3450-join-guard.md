# NEU-3450 — Join a Massachusetts donor only to a donor that looks like one person, then run the join check once

**Ticket:** [NEU-3450](https://linear.app/neuroticsasquatch/issue/NEU-3450) · **Project:** P-NEU-141 "fundlens: state foundation + first state" · **Milestone:** M3 Donors across jurisdictions · **Parent:** NEU-3112
**Read with:** `docs/specs/fundlens-state-foundation-first-state-project-spec.md` §8 · ADR-0017 · `docs/runbooks/massachusetts.md` (*The trial of donors*, *The join check*, Log 2026-12-29) · `CONTEXT.md` (**Join guard**, added at planning; **State threshold**, **Trial**, **Near miss**, **Join check**, **Crosswalk**)
**Blocks:** NEU-3138 (publishing). **Related:** NEU-3434 (merged, rule unchanged), NEU-3447, NEU-3448, NEU-3449.

Planned 2026-12-30. `/implementit NEU-3450` produces **PR 1** (the rule, its tests, the docs). After PR 1 is merged and deployed, `/finishit NEU-3450` runs two commands on vm-01 with Tom's approval and opens **PR 2** (the runbook's log entry). Tom chose two PRs on one ticket.

## 1. What and why

Massachusetts 2024 failed the join check twice: 77.0% at a state threshold of 0.95, and 92.0% on exact joins alone, against 95%. Of the 47 joins labelled two people in the two stored samples, 39 go to a donor whose keys hold more than one middle initial. Such a donor is probably several people, so even an exact key match to it is a wrong join.

This ticket adds the **join guard**: a rule a state's key must pass before its gifts carry a donor's ID. Then it measures the guarded joins once, on a fresh sample. The lead from the stored samples (210 of 216 one person, 97.2%, interval 94.1 to 98.7) was found by looking at them, so it is a hypothesis and not a pass.

**If the check fails, stop.** No second rule, no second seed. Tom then decides whether to publish Massachusetts' donors unjoined.

## 2. Milestone contracts this honours

- One `donor_id` space and one crosswalk. The guard never gives a key a second donor and never changes a donor.
- No state join reaches `app.crosswalk`, silver, the site or the dataset before the check passes. `join_threshold` stays unset in this ticket, so the real run still refuses to run for MA.
- Labelled pairs stay in the private bucket. Only counts go in git, PRs and Linear.

## 3. The rule (decided with Tom, 2026-12-30)

### 3.1 Parts of a key

A contributor key is `LAST, FIRST MIDDLE|ZIP5|EMPLOYER|OCCUPATION` (`normalize.contributor_key`). The working file's `contributor` table has no middle name, so the guard reads the key:

- **Given names:** what follows `, ` in the key's first `|` field. None if there is no comma.
- **Middle initial:** the first letter of the second space-separated word of the given names. A key with one given word, or none, has no middle initial and adds nothing to a count.
- **First name, last name, ZIP5:** the first word of the given names, what precedes `, `, and the second `|` field. Two keys agree on them only when all three are present in both and equal.

### 3.2 The two halves

1. **Middle initials.** A donor is *clean* when its keys together hold at most one distinct middle initial. A state's gift carries a `donor_id` only when its donor is clean. Tom chose to count the joining key with the donor's keys. As the ticket first worded it (the donor's keys alone), `SMITH, JOHN B` could join a donor whose one initial is A, and from the next run the donor would hold two and every state gift on it would be refused.
2. **Name and ZIP5.** A state key that the crosswalk does not hold joins a donor that stood only when one of that donor's standing keys agrees with it on first name, last name and ZIP5. For a key the crosswalk already holds this is true of itself, so only the first half can refuse an exact key.

*Stood* and *standing* mean: in the crosswalk before this run (the table `known` / `prior`).

### 3.3 Where each half is applied

**At the join**, after `attach`, for a state jurisdiction only. For each cluster that stood and took new keys in this run:

- if its standing keys and **all** the new keys placed in it this run hold more than one distinct middle initial, every new key placed in it is refused. All of them, and not just the odd one out: otherwise two new keys with different initials would each pass alone and together make the donor fail at the next stamp;
- otherwise a new key is refused when no standing key agrees with it on first name, last name and ZIP5.

This covers a key joined through another of the state's keys: it is tested by itself against the donor's standing keys, whatever path joined it.

A new key is one the crosswalk does not hold. A returning key (held by the crosswalk, dropped from the working file by a `resolve --full`) is not tested at the join; the stamp tests it.

**At the stamp**, in `crosswalk.onto_silver`, for a state jurisdiction only. A row's `donor_id` is the crosswalk's only when that donor is clean, counted over all its keys in the working file's `crosswalk` table; otherwise NULL. This is what refuses an exact key. It applies to every donor, Massachusetts-only ones included: after the first real run the crosswalk cannot tell those from federal donors. Tom chose this over a record of which keys are federal.

### 3.4 What a refused key carries

**No `donor_id` on its gifts in that state**, exact and linked alike (Tom's choice).

- **Refused exact key.** It keeps its donor in the crosswalk and on federal gifts. Only the state's silver rows get NULL.
- **Refused new key.** It is removed from the working file with `_forget` before overrides, adjudications and `crosswalk.assign`, so it never reaches `app.crosswalk`, which is published. Drop it from `pending_key` and the `new_key` tables too. It is a new key again at the next run, is linked again and judged again. That is intended: a donor that gains a matching key later can take it.
- **A new cluster of state keys alone** is not tested at the join. If it holds more than one middle initial, the stamp gives its gifts NULL from the first run on.

Rejected: a refused linked key becoming its own donor (two behaviours, and refused keys would need re-clustering among themselves); letting every exact key join (84 of 97 one person, 86.6%, where the donor holds several initials).

Overrides and adjudications are not consulted by the guard. An override may name only keys federal silver holds, and the trial applies neither.

### 3.5 One rule, two callers

Write the guard once, in a new module `src/fundlens/resolve/join_guard.py`, as SQL over the working file's tables: the key-part expressions of §3.1, a relation of clean donors, and a function that, given the new keys and the standing crosswalk, returns the refused new keys. `resolve_trial` / `_write_joins`, `resolve_incremental` and `onto_silver` all call it. No caller spells the rule itself.

## 4. Changes

### 4.1 The trial (`runner.resolve_trial`, `_write_joins`)

Apply the join-time test after `attach`, and the stamp-time test to exact keys. `join.parquet`:

- `outcome` gains `refused`. `donor_id` is then the donor the key was refused from.
- New column `refused_as`: `exact` or `linked` on a refused row, else NULL.
- A refused row keeps `match_probability`, `matched_key` and `through_state_key` as a linked row has them. Its near-miss columns are NULL.

In the trial's copy the refused new keys need not be forgotten; marking them is enough, since the copy is deleted.

`TrialRecord` gains, each with a default so the records stored in the two old samples still parse:

- `refused_exact`, `refused_linked`: keys.
- `new_donors_refused`: keys with outcome `none` whose new cluster holds more than one middle initial.
- `amount_exact`, `amount_linked`, `amount_refused_exact`, `amount_refused_linked`, `amount_unjoined`: whole dollars, the sum of `amount_total` over those keys in the build's silver `contributor`.

`exact` and `linked` count joined keys only; `unjoined` stays `keys - exact - linked - refused_exact - refused_linked`. The command prints the new counts and dollars. This is the ticket's cost count: no separate query.

### 4.2 The real run (`runner.resolve_incremental`)

For `jurisdiction != FEDERAL`: after `attach` and before `_extend_unadjudicated`, compute the refused new keys with the shared guard and `_forget` them. Log how many. `Linked` gains `refused: int`. Federal runs are untouched.

### 4.3 The stamp (`crosswalk.onto_silver`, `_current`)

For a state:

- `LEFT JOIN` the guarded crosswalk (crosswalk rows whose donor is clean), so a refused key's rows are written with NULL `donor_id`.
- **Bucket.** `silver/contribution` is split by `donor_id % 256`. A row with no donor goes to the bucket `hash(contributor_key) % 256`, in the same two-digit hex. Every path and reader keeps working, and a donor's lookup filters on `donor_id`, so it never returns such a row.
- The row-count check stays: every row read is written. A key with no crosswalk row is no longer an error for a state, since a refused new key has none.
- `_current` compares against the guarded `donor_id`, so a stamped build with NULLs counts as current.

Federal stamping is unchanged, including its error when a key has no donor.

### 4.4 The sample (`join_check.draw`, `load_sample`)

- The joined pool is `outcome IN ('exact', 'linked')`. The near-miss pool is `outcome = 'none'` as now. A refused key is in neither.
- **A new sample never draws a state key that an earlier stored sample of the same jurisdiction and cycle holds**, in either half (Tom's choice: by key, always, no flag). `load_sample` reads every `sample/*.json` under the cycle's labels prefix and passes their state keys to `draw` as a table. Matching by pair id would not work: a pair's id changes when its donor gains or loses a key.
- `Sample` gains `left_out: int = 0`, the pool rows dropped that way. The command prints it.
- A stored sample read back by its id is returned unchanged.

`Pair.outcome` keeps its three values: a refused key is never sampled.

### 4.5 Docs, in PR 1

- `docs/runbooks/massachusetts.md`:
  - *The trial of donors*: the new output lines; that `RESOLVE_STATE_THRESHOLD=0.95` must be set for this run, since `join_threshold` is unset.
  - *The join check*: the rule; replace "Do not run it again until both of these have landed" with the one run this ticket allows (`--seed 3`, once); on a pass, 0.95 becomes `join_threshold` in NEU-3138 and *Donors* publishes; on a fail, stop, and Tom decides whether to publish Massachusetts' donors unjoined.
  - *Donors*: a refused key's gifts carry no `donor_id`; refused new keys are not in the crosswalk.
- ADR-0017: an amendment dated with the PR, stating the guard, why (the 39 of 47), what a refused key carries, and pass / fail.
- Project spec §8: the guard under the trial, the real run and the check; replace the line that a pair drawn again keeps its labels with the fresh-sample rule.
- `CONTEXT.md`: **Join guard** is already added. Update **Trial** and **Near miss** if their wording no longer holds.

## 5. The run, after PR 1 is deployed (`/finishit`)

Not on a Sunday. Both commands run in the production worker on vm-01, each approved by Tom. Neither changes anything the site, the dataset or the weekly run reads. The models are billed for at most 1,200 short requests.

1. Confirm the worker runs PR 1's commit (read-only).
2. `docker exec -e RESOLVE_STATE_THRESHOLD=0.95 "$W" fundlens resolve --jurisdiction MA --cycle 2024 --trial`
3. `fundlens validate --jurisdiction MA --cycle 2024 --seed 3`, **once**. A rerun that only asks for labels a model failed to give, as the runbook describes, is the same run. A new seed is not.
4. PR 2: one Log entry in the runbook, counts only: the trial's keys and dollars joined and refused; the sample's id, seed, size and `left_out`; the threshold; the three models; how many pairs the first two agreed on; the precision and its interval; passed or failed; what happens next.

If the joined pool is too small to give 200 joined pairs at one a donor, record the size drawn and score it as it is. Do not loosen the rule.

## 6. Acceptance criteria and how each is verified

All are checked in one sitting: tests in the pre-commit hook for PR 1, and the two commands of §5 for PR 2. Nothing waits on a schedule.

| Criterion | Verified by |
| --- | --- |
| The rule is committed before the fresh sample is drawn | PR 1's merge commit is older than the seed 3 sample object; the Log entry names both |
| The trial refuses a donor with two middle initials, and one with no key of the same name and ZIP5, for exact, linked and through-another-key joins | Integration tests on `resolve_trial` reading `join.parquet` |
| The real run refuses the same cases | Integration tests on `resolve_incremental` with a test-only `join_threshold`: the refused new key is absent from `app.crosswalk` and the working file |
| Two new keys with different initials joining one clean donor are both refused | A test on each of the trial and the real run |
| A refused exact key keeps its donor in the crosswalk, and the state's silver rows for it have NULL `donor_id` in a valid bucket; a second stamp finds the build current | Integration test on `onto_silver` |
| Federal resolve and stamping are unchanged | The existing federal tests pass untouched |
| The fresh sample holds no key of an earlier one | A test: draw seed 1, store it, draw seed 2 from the same trial, assert no shared state key and `left_out > 0` |
| Old samples and trial records still load | A test parsing a `TrialRecord` and `Sample` without the new fields |
| The trial prints keys and dollars joined and refused | A test on the record's counts and amounts; then the Log entry (PR 2) |
| The Log gives the seed 3 result | PR 2 |
| The runbook and ADR-0017 state the rule and pass / fail | PR 1's diff |
| No name or contributor key from the samples is in the repo, the PRs or Linear | Test fixtures use invented names; review of both diffs |

Unit-test the key-part expressions too: no comma, one given word, a multi-word middle, a missing ZIP5.

Share one seeded working file across the integration tests of a module, as the existing trial tests do, and check the hook's slowest-tests list after the commit.

## 7. Out of scope

- Federal donors, the linkage model, re-clustering, the cluster cap.
- Setting `join_threshold`, the real run in production, publishing, the dataset and the methodology page: NEU-3138.
- Cycles other than 2024.
- Splitting federal donors that hold several middle initials. It is the deeper fix, changes live donors and needs a `resolve --full`.
- A second rule or seed after a fail.

No validation ticket is needed: no check here is slow.

## 8. Risks

- **The rule is stricter than the one counted on the stored samples** (the joining key's initial now counts, and a cluster takes no new key if the run's new keys would give it two initials). Fewer joins, likely no lower precision. The trial's counts show the cost before the check is run.
- **Mixed-case or odd names.** Given names are parsed from the key by spaces. A two-word first name (`MARY ANN`) reads `A` as a middle initial. That errs toward refusing.
- **Stale stamps.** A cycle's silver is stamped when it is resolved. A donor that turns unclean later leaves an older cycle's state gifts stamped until that cycle is resolved again. The same holds today for any crosswalk change; NEU-3138 decides whether the weekly run should restamp every live state cycle.
- **Relinking refused keys weekly.** Each run links the refused new keys again. The trial's `refused_linked` count says how many; if it is large, NEU-3138 weighs it.
- **No contributor counts or gift sizes for a guarded state (found in review).** `sql/gold/01_candidate_cycle.sql` calls a state's cycle resolved only when every gift has a `donor_id`. One refused gift makes `contributor_count` NULL for all its candidates, and so leaves out their gift sizes; top donors still fill. The site then leaves both out, so nothing wrong is shown. Loosening that test alone would break `gold_candidate_gift_size_total`, which needs the gift sizes to add up to `total_individual`. NEU-3138 decides what the two should say, before it publishes.
- **Labels by models only.** As in ADR-0017: an error all three share does not show.
