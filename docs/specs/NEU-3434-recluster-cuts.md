# NEU-3434 — Stop re-clustering from cutting one person into several donors

**Ticket:** [NEU-3434](https://linear.app/neuroticsasquatch/issue/NEU-3434) · **Project:** P-NEU-131 "fundlens: Maintenance" (no milestone, no project spec)
**Read with:** `docs/spikes/donor-pair-labels.md` (the evidence, and § How to re-run) · `docs/specs/NEU-3101-donor-pair-labels-spike.md` (how the labels were made) · ADR-0010 (re-clustering) and its 2026-11-03 amendment · ADR-0009 · `CONTEXT.md` (**Parted pair** and **Bridge key**, added at planning; **Vetoed pair**, **Re-clustering**, **Cluster cap**, **Component**, **Chain**, **Pair label**)
**Related:** NEU-3101 (merged, PR #391), NEU-2122 (built re-clustering). **Blocks:** NEU-3445 (the production run, **Validates:** this), NEU-3138.

Planned 2026-12-30. `/implementit NEU-3434` produces **one PR**, end to end with no checkpoint: the scripts, the write-up, the ADR amendment, and the rule change with its test if a candidate passes.

## 1. What and why

Re-clustering breaks up chains. It also parts keys of one person: of 157 sampled parted pairs, 112 (71.3%) are one person, and of the 64 with a direct edge, 62 are. Which rule makes those cuts is not measured. This ticket measures it, tries the candidate changes pinned below, and changes the rule only if a fresh labelled sample passes a rule fixed here.

"No candidate passes, the rule is unchanged" is a valid result.

### 1.1 Decisions pinned (grilled 2026-12-30)

| Decision | Pinned | Why (rejected alternative) |
|---|---|---|
| When the counts are taken | **In implementation.** This spec fixes the attribution, the candidates, the ranking and the pass rule first. | No checkpoint, as NEU-3101. Rejected: counting during planning; splitting the ticket in two. |
| Attribution | **Replay with a rule lifted** (§4 step 2). | It covers all 157 pairs. Rejected: direct edges only (silent on 93 pairs, 50 of them one person); the first refusal on a path (depends on the path picked). |
| Candidates | **Same-name edges first, bridge keys attach last, a higher cap** (§4 step 3). | The first two keep both of ADR-0010's guarantees. Rejected: vetoing by a piece's main name, which lets a cluster hold a vetoed pair. |
| Pass rule | **Joins at least 90% one person with the interval's lower end at 85% or more; separations two people more often than one, or fewer than 1,000 of them** (§4 step 5). | Strict enough not to add wrong joins before NEU-3138's 95% check. Rejected: 95% on the point estimate; the spike's over-50% rule. |
| Fresh samples | **One, for the best-ranked candidate.** If it fails, the rule is unchanged: no runner-up. | One try at the pass rule. Rejected: a sample per candidate; a second try. |
| Data access | **As NEU-3101:** kumadrome, a container and volume of its own, new tokens from the user. | Rejected: the vm-01 worker. |
| The weekly run | **The changed rule ships live, with no setting.** `attach` uses it for new keys from the next Sunday; standing donors change only at a full resolve. | `attach` never splits or merges a standing cluster. Rejected: a setting defaulting to the old rule; a second rule kept for `attach`. |
| The production run | **NEU-3445**, created at planning. | Rejected: folding it into NEU-3138. |

Defaults confirmed in one question: candidates are compared with today's rule replayed on the same copy, never with the live clusters; the fresh sample is 2024's keys, 200 a direction; scripts in `docs/spikes/neu-3434/` and only the winner moves into `src/`; DIME's figures are context; a main cause no candidate addresses leaves the rule unchanged.

Standing rules: no person labels or looks at any pair; no name, key, employer, ZIP or `donor_id` of a sampled pair in the repo, in anything a script prints, in the PR or in Linear; cap the container's CPUs and memory from the start.

## 2. What was read at planning

- `recluster_component` (`src/fundlens/resolve/cluster.py`) takes a component's edges at or above the cluster threshold strongest first, ties in key order, and refuses a union when the two pieces together pass `max_keys`, or when **any** first name in one piece is a vetoed pair with **any** first name in the other. A refused union is never retried.
- A piece's name set therefore grows through bridge keys and nickname pairs, and can refuse a key whose own name is no vetoed pair with the key it has an edge to. The veto is not transitive: JACK and JOHN are a nickname pair, JOHN and JONATHAN are close, JACK and JONATHAN are a vetoed pair. That would explain the 38 of 64 directly cut pairs with one first name on both keys. **Asserted, not measured:** step 2 measures it.
- Match probabilities pile up near 1.0, so "strongest first" is largely key order. **Asserted, not measured:** step 2 reports the share of each replayed component's edges that tie at the top score.
- `attach` (the incremental run) calls the same function with standing clusters `fixed`.
- NEU-2122's post-merge run on 2024 alone: the cap changed nothing above 180 keys; the veto did the cutting. The working file now holds every cycle (34 million keys), so the cap may bind now.
- The live clusters are not one `recluster` of `component`: weekly `attach` runs added keys since the `resolve --full` of 2026-12-20. The replay may not reproduce every parted pair.
- `fundlens recluster` needs Postgres (overrides check, adjudications), which the spike's container has not. The scripts call `cluster.recluster` themselves and stop before overrides and adjudications.
- The spike's volume and env file are gone; its samples and labels are in `fundlens-labels` under `spike=neu-3101/` (`sample/first.json` holds each missed pair's `cause` and `one_component`; `labels.json` the labels).

## 3. Definitions

- **Parted pair, bridge key:** `CONTEXT.md`'s. The 157 are the first sample's missed pairs with `one_component` true.
- **Replay:** `cluster.recluster` with production's cap and cluster threshold, run on the copy's `component`, `edge` and `contributor` tables, writing its clusters to a scratch file. The **baseline** every candidate is compared with.
- **Candidate:** the replay with one change of §4 step 3.
- **Newly joined / newly separated:** a pair of 2024 keys in one cluster under the candidate and two under the replay, or the reverse.
- Intervals are 95% Wilson intervals (`join_check.wilson`). An unsure label is neither right nor wrong and stays in the denominator.

## 4. Steps

### 0. Set up (needs the user, once)

The user puts in `/home/claude/.config/fundlens/neu-3434.env`, mode 600: `SPIKE_R2_ENDPOINT`; `SPIKE_DATA_ACCESS_KEY_ID` and `SPIKE_DATA_SECRET_ACCESS_KEY` (Object Read on `fundlens-data`); `SPIKE_LABELS_ACCESS_KEY_ID` and `SPIKE_LABELS_SECRET_ACCESS_KEY` (Object Read & Write on `fundlens-labels`); `DEEPINFRA_API_KEY`. If it is missing, say so and stop.

A task target `spike:neu-3434`, as `spike:neu-3101` in `Taskfile.yml`: a container of its own, `--memory 24g --cpus 4`, the repo read-only, the volume `fundlens-neu-3434`. The scripts reuse `docs/spikes/neu-3101/common.py` and `fetch.py` by import or by the same pattern; they write new objects under `spike=neu-3434/` and read `spike=neu-3101/`. They never write under `spike=neu-3101/` except new labels to `labels.json`, which is how a pair keeps its labels.

Record `/v1/meta`'s `model_version`. Stream `/data/fundlens/resolution/resolve.duckdb` from the worker on vm-01 with one read command, not on a Sunday and with no job running there; check it opens, holds its five tables, and that its `resolved_with` stamp names the live model. If the live model is no longer `20261220T220707Z`, the spike's `cause` and `one_component` no longer describe this file: recompute `one_component` for the 600 missed pairs from the new copy, report how many are parted now, and carry on with those.

### 1. Check the replay

Run the replay. Report how many of the parted pairs it leaves in different clusters. Those it joins were parted by `attach`, not by `recluster`: count them apart, by label, and leave them out of step 2's attribution. Report the replay's summary line (`Reclustered.summary()`), its wall time and peak memory, and how many components were oversized and how many inconsistent.

### 2. Attribute each parted pair

For each component holding a parted pair, run `recluster_component` three more times: without the cap (`max_keys` above the component's size), without the veto (no vetoed pairs), without both. Each pair is then:

| Cause | When |
|---|---|
| `cap` | lifting the cap alone joins it, lifting the veto alone does not |
| `veto` | lifting the veto alone joins it, lifting the cap alone does not |
| `either` | each alone joins it |
| `both needed` | only lifting both joins it |

A `veto` or `both needed` pair is split further, from the replay's own state at the first refused union on any path that would have joined the two keys' final pieces (instrument the function in the script, not in `src/`):

- **own names:** the two keys' first names are themselves a vetoed pair. The rule did what it says; the labels say whether it was right.
- **a third key's name:** their own names are no vetoed pair. Then: did the conflicting name reach its piece through a bridge key, through a nickname pair, or neither.

Report every cell by pair label (one person, two people, unsure), for the directly cut pairs and the chained ones apart. Report too the share of edges tied at the top score in these components. This is the first box of the Definition of done.

### 3. Build the candidates

In `docs/spikes/neu-3434/`, as variants of `recluster_component` the scripts pass in (patching `cluster.recluster_component` for a run, as `common.py` patches `adjudicate.TIMEOUT_SECONDS`). Each keeps the function's contract: deterministic, `fixed` honoured, a refused union never retried.

- **`same_name_first`:** among edges of equal probability, those whose two keys carry the same first name (both present and equal) come first; then key order as now. Then, measured as a second form if the first joins fewer than half of the one-person `a third key's name` pairs: every same-name edge at or above the cluster threshold before any other edge, whatever its probability.
- **`bridges_last`:** edges with a bridge key at either end are held back until every other edge is taken, then taken strongest first. A bridge key so joins the piece its strongest edge reaches and can no longer be the reason two named groups are in one piece.
- **`both_orders`:** the two together: same-name edges, then other edges between full names, then bridge edges.
- **`cap_500`, `cap_1000`:** the replay with `max_keys` 500 and 1,000. Built only if step 2 gives `cap` or `either` at least 10 one-person pairs.

The three order candidates guarantee what the replay does: no cluster holds a vetoed pair or passes the cap. Assert both on each candidate's output with a query, and report the largest cluster.

### 4. Score every candidate on the spike's labels, and rank

For each candidate against the replay, over 2024's keys: how many of the parted pairs it joins, by label; how many of the first sample's 400 `wrong` and 200 `control` pairs it separates or keeps, by label; how many pairs it newly joins and newly separates in all, and in how many clusters; DIME's precision and recall, overall and top 10,000, built as the spike's `compare.py` does, for context only.

**Rank**, fixed here: one-person parted pairs joined, minus two-people parted pairs joined, minus one-person `control` pairs separated. Highest wins; a tie goes to the candidate earlier in step 3's list. A candidate whose score is not above zero is not ranked. If none is ranked, or step 2 puts most one-person pairs under **own names**, go to step 6 with the rule unchanged.

These labels chose the candidate, so they do not judge it. Step 5 does.

### 5. Fresh sample for the winner (400 pairs, seed 4)

As the spike's `changed.py`: 200 newly joined and 200 newly separated pairs of 2024 keys, by the seeded hash, at most one pair a cluster (the candidate's for joins, the replay's for separations); a set under 200 is taken whole. Each key shown as its own 2024 record. Labelled by `deepseek-ai/DeepSeek-V4-Flash` and `Qwen/Qwen3-235B-A22B-Instruct-2507`, with `zai-org/GLM-5.3` settling, prompt `adjudicate_v1`, `APPLY_CONFIDENCE` 0.8, requests given 600 s. Time each model on 20 pairs first; replace one that hangs or passes 5% invalid replies, and say with what. Stored under `spike=neu-3434/`.

**The pass rule**, fixed here before any result:

- **Joins:** at least 90% of the sampled newly joined pairs are labelled one person, and the interval's lower end is at 85% or more.
- **Separations:** more of the sampled newly separated pairs are labelled two people than one person; or the candidate newly separates fewer than 1,000 pairs in all.
- At least 1,000 pairs are newly joined in 2024.

All three, or the rule is unchanged. Report both directions with counts, intervals and the unsure share; say a figure is weak where over 25% are unsure.

### 6. Change the rule, or do not

**If it passes:**

- Move the winning rule into `recluster_component` (or, for a cap, `resolve_max_cluster_keys`'s default in `settings.py`). One rule, no setting, no old path. `recluster` and `attach` both get it by calling the function.
- A test in `tests/unit/test_cluster.py`: a made-up component, shaped like the commonest measured cause, that today's rule cuts and the new rule keeps whole; written to fail on `main`'s function first. And one showing a chain is still cut: two vetoed first names joined through a bridge key end in different clusters. Existing tests of `fixed`, the cap and determinism still pass. Made-up names only.
- Update the module docstring, `recluster_component`'s docstring, **Re-clustering** in `CONTEXT.md` ("strongest first" gains the new order), and the project spec §6.4's sentence on the order if it states one.
- Amend ADR-0010 with a dated section: the measured causes, the rule now, the fresh sample's figures, that standing donors change at the next `resolve --full` (NEU-3445), and that `attach` uses the rule from the first weekly run after deploy.
- The methodology page states the rule in one sentence (ADR-0010). Change it only if the sentence is no longer true.

**If it does not:** nothing under `src/` or `tests/` changes. ADR-0010 is amended with what was measured and that the rule stands. The write-up proposes tickets for what the counts point at; none is created. Tell the user to cancel NEU-3445.

### 7. Clean up

Read `/v1/meta` again. Delete the volume and the env file. Tell the user to revoke the two tokens.

## 5. The write-up

`docs/spikes/reclustering-cuts.md`, in the shape of `docs/spikes/donor-pair-labels.md`: a table of what ran, when, on what, at which commit, with the seeds and models; the pass rule and the rank, copied from this spec, **above** any result; then a section per step naming the script behind each figure; then the verdict; then how to re-run. Counts and shares only. It says no person checked a label.

## 6. Acceptance criteria and how each is verified

All are checked in one sitting with the PR open. Nothing waits on a schedule or a deploy.

| Criterion | Verified by |
|---|---|
| The write-up says how many parted pairs the cap cut and how many the veto, by one person, two people and unsure | Step 2's table; its cells sum to the parted pairs the replay reproduced, and those plus step 1's `attach` count sum to the parted pairs |
| The pass rule is written down before the results | This spec's §4 step 5, committed before any script runs (first commit on the branch), and repeated above the results in the write-up |
| The change is scored on the spike's labels and on a fresh sample, each with a 95% interval | Steps 4 and 5's sections; each interval recomputed with `join_check.wilson` from the counts shown |
| If it passes, a test covers a component cut before and whole now | The new test fails with `main`'s `recluster_component` and passes on the branch: run `task test -- tests/unit/test_cluster.py` both ways and paste both |
| If it passes, no cluster holds a vetoed pair or passes the cap | Step 3's two queries on the winner's output, counts in the write-up |
| If it does not, the write-up says so and `git diff main -- src tests` is empty | Reading the verdict; the diff |
| ADR-0010 is amended with the outcome | Reading it |
| No name or contributor key from the labels is in the repo, the PR or Linear | `git grep` over the PR's diff for a surname taken from the sample at review time, expecting no match |
| `/v1/meta` shows the same `model_version` before and after | The two readings in the write-up's first table. A direct read: kumadrome holds no credential that can write to production |
| The pre-commit hook passes | Its summary pasted in the PR |

The one slow check, that production's donors are right under the changed rule after a `resolve --full`, is **NEU-3445**. Weighed against it: nothing faster tests it, since the full resolve is itself the thing checked; step 5 is its bounded version, on 2024's keys in a copy.

## 7. Out of scope

The Splink model, its comparisons and its thresholds; the veto's definition of a vetoed pair and the nickname table (they are the model's, by ADR-0010's amendment); pairs the blocking rules never compare (NEU-3436); adjudication (NEU-3435, NEU-3439); the production `resolve --full`, load and publish (**NEU-3445**); re-running Massachusetts' join check (NEU-3138); cycles other than 2024 for the samples; a fresh sample for any candidate but the winner; creating follow-up tickets.

## 8. Risks

- **The file moved on.** A weekly run or a `resolve --full` since 2026-12-29 changes the copy. Step 0 says what to do; the figures then differ from the spike's 157.
- **Order candidates can separate as well as join.** A new order refuses different unions. Step 4 counts both directions and the pass rule reads both.
- **Labellers share blind spots**, and `control` bounds only one direction. Said beside every share.
- **Chosen and judged on different labels, but by the same models.** The fresh sample guards against fitting the 157, not against the models' bias.
- **Memory and time.** The replay holds offending components in batches (NEU-2325) and ran inside production's limits; each candidate is one more replay. Record wall time and peak memory for each; if one passes an hour, stop and look at where the time goes before running the rest.
