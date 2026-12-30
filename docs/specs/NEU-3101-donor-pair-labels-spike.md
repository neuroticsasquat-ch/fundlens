# NEU-3101 — Spike: label donor pairs with models, then test middle names, name frequency and adjudication

**Ticket:** [NEU-3101](https://linear.app/neuroticsasquatch/issue/NEU-3101) · **Project:** P-NEU-131 "fundlens: Maintenance" (no milestone, no project spec)
**Read with:** the v1 project spec §6.3, §6.8, §6.9 · `CONTEXT.md` (**Pair label**, widened at planning; **Wrong pair** / **Missed pair**, added at planning) · ADR-0005, ADR-0009, ADR-0010, ADR-0017
**Blocked by:** nothing. **Related:** NEU-3138 (built the three-model labeller, PR #389; stopped at 77% and 92% against 95%, and waits on better matching), NEU-3135, NEU-2055, NEU-2182, NEU-2188, NEU-2189.

Planned 2026-12-29. `/implementit NEU-3101` produces **one PR**: the scripts under `docs/spikes/neu-3101/` and the document `docs/spikes/donor-pair-labels.md`. Nothing under `src/`, `sql/`, `frontend/` or `tests/` changes, and nothing in production changes.

## 1. What and why

Resolution can't be tuned further because DIME, the only thing that scores it, is wrong about most of the pairs left to fix (79 of 100 sampled wrong pairs were DIME's error on 2026-11-03), and nobody has looked at missed pairs at all. The spike labels a sample of both with models, then uses the labels to say whether three changes are worth building: a middle-name comparison, a name-frequency adjustment, and adjudication. "Our misses are mostly DIME's errors, so leave Splink alone" is a valid result.

### 1.1 Decisions pinned (grilled 2026-12-29)

| Decision | Pinned | Why (rejected alternative) |
|---|---|---|
| Where it runs | **kumadrome, in this clone's app container, end to end by the agent.** Inputs are copies read from the private bucket and one copy of the live working file. | Nothing on vm-01 is touched, no deploy is refused, no Sunday clash, and no step waits on the user. Rejected: the vm-01 worker (code merged first, hours of approved hand steps); a split of the two. |
| Spike code | **Committed scripts under `docs/spikes/neu-3101/`.** They import fundlens's own functions (`adjudicate.ask_in_batches`, the prompt, `model.settings`, `cluster`, `validate.label`) so labels and clustering are production's. No CLI command, no tests. | The follow-up tickets build properly whatever is kept. Rejected: generalising `join_check` in `src/` now (pays off only if a labelled sample becomes a standing score); throwaway code. |
| Sample size | **Double the ticket's:** 400 / 400 / 200 / 200 first, and 200 per variant per direction after. About 2,400 pairs. | Labelling is nearly free ($0.03 and 2 minutes per model per 400 pairs on 2026-12-29); size only narrows the intervals, to about ±5 points. Rejected: the ticket's 1,200 (±7 to ±10); 1,000 per group (a slow third model could take an hour). |
| Adjudication's labellers | **Three models, none of them adjudication's.** Qwen3-235B and GLM-5.3 label, a fourth settles. | DeepSeek V4 Flash with `adjudicate_v1` is both adjudication's model and the labeller's first: judged by the labeller as built, it would largely agree with itself. Rejected: the same three with a caveat; dropping DeepSeek from every group (labels would no longer be NEU-3138's labeller's). |
| Verdicts | **A rule fixed here, before any result** (§6). The agent applies it; there is no checkpoint. | Rejected: a checkpoint for the user to decide; unfixed judgement argued in the document. |
| R2 access | **A second private bucket, `fundlens-labels`,** with its own read-write token, and a read-only token on `fundlens-data`. | kumadrome cannot write to production's bucket at all. Rejected: one read-write token on `fundlens-data`; read-only plus an upload from vm-01 at the end (a file crossing machines). |

Defaults confirmed in one question:

- **A pair is two contributor keys, each shown to the labellers as its own single record**, never its cluster. A label is then a fact about the pair that every model variant can be scored on.
- **One read-only copy of the live working file** (22.4 GB) is streamed from vm-01, not on a Sunday.
- **Middle name is read from the contributor key**, whose name part is `LAST, FIRST MIDDLE`. **Name frequency is Splink's term-frequency adjustment** on the exact first-name and last-name levels.
- **The four variants train on 2024 alone, here.** If one does not fit kumadrome's memory, stop and report; do not shrink the data.
- **The ticket list is proposed in the document** and created only after the user accepts it.
- **At the end** the agent deletes the data copies and the user revokes the two tokens.

Standing rules that apply: no person labels or eyeballs any pair; time a model on real requests before relying on it; no labelled name in git, the PR or Linear.

## 2. What was read at planning

- `src/fundlens/resolve/join_check.py` is tied to a state trial: its sample is a state key against a federal donor and its labels are stored per state and cycle. Its asking and settling are reusable (`adjudicate.ask_in_batches`, `ModelLabel.label`, the agree-or-third rule in `check`, `wilson`); its sampling and storage are not.
- `JOIN_CHECK_SECOND_MODEL` defaults to `Qwen/Qwen3.8-Max`, which hung on 2026-12-29. `Qwen3-235B-A22B-Instruct-2507` worked. The scripts name their models themselves and do not read that default.
- Silver `contributor` has `name_first`, `name_last`, `name_suffix` and `name_raw`, and no middle name. The contributor key is `name|zip5|employer_norm|occupation_norm` with the name as `normalize.Name.norm` spells it.
- The working file is not in R2. It is `/data/fundlens/resolution/resolve.duckdb` in the worker on vm-01, with `contributor`, `edge`, `component`, `cluster` and `unadjudicated`.
- 2024's `resolve --full` peaked at 24.54 GiB on a 32 GB box (`docs/capacity.md`). kumadrome has 30 GB of memory, 8 CPUs and 346 GB of free disk.
- `fundlens diagnose --sample` draws wrong pairs from clusters of 50 keys or fewer by a hash. Nothing draws missed pairs.

**Asserted, not measured**, each checked by the step named:

- That R2 tokens are scoped per bucket and not per prefix (step 0).
- That a 2024-only training run fits kumadrome with DuckDB limited to about 18 GB and spilling to disk (step 4's baseline, run first).
- That Splink's term-frequency adjustment works with `retain_matching_columns=False` as `model.settings()` sets it (read Splink's documentation before writing the variant; do not write it from memory).
- The exact DeepInfra id of the Qwen model, and which fourth model is available (step 2).

## 3. Definitions

- **Wrong pair, missed pair, pair label, labelled key, reference label, direct pair, chained pair:** `CONTEXT.md`'s.
- **Live clusters:** the `cluster` table of the working-file copy, restricted to keys in 2024's newest resolved build.
- **Top 10,000:** DIME's 10,000 donors with the most matched dollars in 2024, as `validate` scores its top scope (`validate.DEFAULT_TOP`).
- **Baseline:** `model.settings()` as it is on `main`, trained on 2024's keys alone, clustered and re-clustered with production's thresholds and cap, with no overrides and no adjudications applied.
- **Variant:** the baseline plus one change: `middle`, `frequency`, or `both`. Same data, seeds, thresholds and clustering.
- **DIME's error:** a wrong pair labelled the same person, or a missed pair labelled different people. **Ours:** the reverse. **Unsure** is reported as its own count and belongs to neither.

## 4. Steps

### 0. Set up (needs the user, once)

The user creates the private bucket `fundlens-labels` and gives the agent, in a file outside the repo (`/home/claude/.config/fundlens/neu-3101.env`): the R2 endpoint, an Object Read token on `fundlens-data`, an Object Read & Write token on `fundlens-labels`, and `DEEPINFRA_API_KEY`. If a token cannot be limited to one bucket, stop and say so.

The scripts run in the app container through a `task` target that passes that file as environment, with their own data directory on a volume of their own. They never use the dev stack's MinIO or its data directory.

Record `/v1/meta`'s `model_version` now.

Copy in, read-only:

- 2024's newest resolved build's silver `contributor` and `contribution` partitions, DIME's `reference/dime/v4.0/cycle=2024/fec_individual.parquet`, and the live model's JSON, from `fundlens-data`.
- The working file, streamed from the worker on vm-01 with one read command over `ssh vm-01`, not on a Sunday, and checked to open and to hold its five tables. Its `resolved_with` stamp must name the live model.

### 1. Draw the first sample (1,200 pairs, seed 1)

Build the labelled keys as `validate.label` does, with the live clusters as `donor_id`. Then draw, by a seeded hash, uniformly within each group:

| Group | Size | Drawn from |
|---|---|---|
| `wrong` | 400 | Wrong pairs in live clusters of 50 keys or fewer (`diagnose.SAMPLE_MAX_KEYS`, so the figure compares with November's 79 of 100) |
| `missed_top` | 400 | Missed pairs whose reference label is in the top 10,000 |
| `missed_rest` | 200 | Missed pairs of every other reference label |
| `control` | 200 | Pairs both join, of two different keys |

At most one pair a live cluster in `wrong` and `control`, and one a reference label in the missed groups, so one large donor is not counted as many findings. A pair of one key with itself (a key DIME gives two labels) is left out. The document reports each group's population and how many wrong pairs lie in clusters of more than 50 keys.

For each missed pair, record its cause from the working file and the live model:

- **never compared:** no blocking rule (`model.BLOCKING_RULES`) puts the two keys together;
- **scored too low:** blocked, with no `edge`, or an `edge` under the cluster threshold;
- **cut in re-clustering:** one `component`, different `unadjudicated` clusters;
- **split afterwards:** one `unadjudicated` cluster, different `cluster`s (an override or adjudication);
- **not chained:** anything else, an edge at the threshold between keys that still ended apart.

Each sample is stored in `fundlens-labels` under `spike=neu-3101/sample/` with everything the labellers are shown.

### 2. Label

Each pair is asked as `fundlens adjudicate` asks, with `adjudicate_v1`, one key's record as group A and the other's as group B. No labeller is told what DIME, fundlens or another model said. A verdict under `APPLY_CONFIDENCE` or a reply that is no verdict counts as unsure; past 5% invalid replies from one model, stop.

- First: `deepseek-ai/DeepSeek-V4-Flash`. Second: Qwen3-235B-A22B-Instruct-2507, by its exact DeepInfra id. Both label every pair.
- Third: `zai-org/GLM-5.3` settles every pair the first two did not both call the same or both call different. Its label is the pair's, unsure included.
- Before the first full run, time each model on 20 real pairs and record tokens, cost and latency. A model that hangs or goes past 5% invalid is replaced, and the document says with what.

Labels are kept by pair and model in `fundlens-labels` under `spike=neu-3101/labels.json`, so a pair drawn again keeps its labels and a broken run resumes.

Report: how often the first two agreed, per group; the labels per group; `control`'s share labelled the same, which is the check on the labellers; and the share that is DIME's error in `wrong`, `missed_top` and `missed_rest`, each with its 95% Wilson interval, the missed groups split by cause. The document says that no person checked a label.

### 3. Train the baseline and three variants

In a scratch working file each, never through `resolve_full` (it writes the crosswalk, silver and a model to R2) and never in the copy of the live working file.

- **`middle`:** a middle-name column derived from the key, and a comparison of four levels: either missing; equal; one is the other's initial; different.
- **`frequency`:** term-frequency adjustment on the exact level of first name and of last name.
- **`both`.**

Run the baseline first and record its wall time and peak memory. If it does not fit, stop and report.

For each of the four, report: DIME's precision and recall, overall and top 10,000, for context only; and on the first sample's labels, per group, how many pairs it joins. The baseline differs from the live model (2024 alone, no overrides or adjudications), so the document also gives how many of the first sample's pairs the baseline and the live clusters treat alike.

### 4. Draw and label a fresh sample per variant (up to 1,200 pairs, seed 2)

For each variant, two sets against the baseline, over every pair of 2024 keys and not only labelled keys: pairs it **newly joins** and pairs it **newly separates**. Report each set's size. Draw 200 from each, uniformly by the seeded hash, at most one pair a cluster (the variant's for joins, the baseline's for separations); a set of fewer than 200 is taken whole. Label as step 2.

Report, per variant and direction, the share it got right (newly joined and labelled the same; newly separated and labelled different) with its interval.

### 5. Judge adjudication (200 candidates, seed 3)

Select candidates from the working-file copy as `adjudicate.select` does, with the overrides file on `main` and no fingerprint set aside. Draw 100 of kind `cluster` and 100 of kind `pair` by the seeded hash.

- Ask `deepseek-ai/DeepSeek-V4-Flash` with `adjudicate_v1`: adjudication's answer today. Nothing is written to `app.adjudication`.
- Label each candidate, shown as adjudication shows it, with Qwen3-235B and GLM-5.3, and a fourth model settling. The fourth is chosen from DeepInfra's list, is not DeepSeek, and is timed on 20 requests first.

Report: of adjudication's confident merges, the share labelled the same; of its confident splits, the share labelled different; each with its interval; and how many answers were unsure or under 0.8.

### 6. Verdicts and tickets

The rule, fixed before any result:

- **A model change is `build`** when, on its fresh sample, both directions are right more often than not with each interval's lower end above 50%, and it changes at least 1,000 pairs in 2024. **`drop`** when either direction's upper end is under 50%. **`leave`** otherwise.
- **Adjudication is `build`** (run it again and fix the apply rule) when its merges and its splits each match the labels at 90% or more. **`drop`** under 75% on either. **`leave`** otherwise.

The document ends with the three verdicts, each beside the figures that gave it, and a proposed ticket list for the user to accept or reject. Two entries are already known: moving `JOIN_CHECK_SECOND_MODEL`'s default off the model that hangs, and what NEU-3138 needs before its join check is run again. No ticket is created in this one.

### 7. Clean up

Read `/v1/meta` again. Delete the spike's data directory and the env file from kumadrome. Tell the user to revoke both tokens.

## 5. The document

`docs/spikes/donor-pair-labels.md`, in the shape of `docs/spikes/raw-electronic-filings.md`: a table of what was run, when and on what; a headline; then one section per step with its figures, naming the script that produced each. Counts and shares only. No name, key, employer, ZIP or `donor_id` of a sampled pair appears in it, in the scripts, in anything the scripts print or log, in the PR or in Linear.

## 6. Acceptance criteria and how each is verified

All are checked in one sitting once the PR is open. None waits on a schedule or a deploy, so there is no validation ticket.

| Criterion | Verified by |
|---|---|
| The document is merged, with the seeds, each group's size and population, and every model used | Reading its first table |
| It reports how often the first two labellers agreed, and says no person checked the labels | Reading step 2's section |
| It gives the share of `wrong`, `missed_top` and `missed_rest` that is DIME's error, each with a 95% interval, the missed groups split by the five causes | Step 2's section; each interval recomputed with `join_check.wilson` from the counts shown |
| It compares the baseline with `middle`, `frequency` and `both`, on the first labels and on a fresh sample of what each changed | Steps 3 and 4's sections: four rows on the first labels, six fresh-sample figures |
| It says how often adjudication's answers match the labels, merges and splits apart | Step 5's section |
| It ends with build, drop or leave for each of the three, by §4 step 6's rule, and a proposed ticket list | The last section; each verdict follows from the figures beside it |
| The samples and labels are in `fundlens-labels`, and no donor's name from them is in the repo, the PR or the ticket | Listing `spike=neu-3101/` in the bucket; `git grep` over the PR's diff for a surname taken from the sample at review time, expecting no match |
| `/v1/meta` shows the same `model_version` before and after | The two readings in the document's first table. This is a direct read, not a wait: kumadrome holds no credential that can write to production, which is the stronger guarantee |
| The pre-commit hook passes | Its summary pasted in the PR |

## 7. Out of scope

Changing the production model, its thresholds or the adjudication apply rule; a new full resolve; running `fundlens adjudicate` for real; resolving organizations or payees (ADR-0011, ADR-0012); cycles other than 2024; changing the published scores or the methodology page; generalising `join_check` in `src/`; changing `JOIN_CHECK_SECOND_MODEL`'s default; re-running NEU-3138's join check; creating the follow-up tickets.

## 8. Risks

- **Memory.** A 2024 training run peaked at 24.54 GiB in production. If the baseline cannot finish here under a lower DuckDB limit with spill, the spike stops at step 3 and reports steps 1 and 2, which stand on their own.
- **Labellers share blind spots.** Three models can agree and be wrong, and no person checks them. `control` bounds only one direction. The document says so beside every share.
- **Single records give thin evidence.** Shown one record a side, labellers may answer unsure more often than the join check's did. The unsure share is reported per group; if it passes 25% in a group, the document says that group's figure is weak, and no rule in §4 step 6 counts unsure as right.
- **The baseline is not the live model.** Variants are compared with the baseline, never with the live clusters.
