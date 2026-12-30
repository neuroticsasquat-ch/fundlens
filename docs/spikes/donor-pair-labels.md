# Donor pair labels: where 2024's donors are wrong, and whether three changes would help

Measured for [NEU-3101](https://linear.app/neuroticsasquatch/issue/NEU-3101) on 2026-12-29 and
2026-12-30 UTC, to the spec `docs/specs/NEU-3101-donor-pair-labels-spike.md`. **No person checked any
label here.** Three language models gave them, and three models can share a blind spot. Nothing under
`src/`, `sql/`, `frontend/` or `tests/` changed, and production was only read.

The document holds counts and shares alone. The samples and labels name private individuals and are in
the private bucket `fundlens-labels`, under `spike=neu-3101/`.

| What | Value |
| --- | --- |
| Run | 2026-12-29 22:37 to 2026-12-30 04:00 UTC, kumadrome (8 CPUs, 30 GB), one container limited to 24 GB, DuckDB 2.0.1 limited to 18 GB, Splink 5.0.0 |
| Code | `main` at `b202f3b`; scripts in `docs/spikes/neu-3101/` |
| Cycle | 2024, silver build `20261224T130946Z`; bronze `indiv` of 2026-12-23, which `validate.label` reads |
| Working file | The worker's `resolve.duckdb`, every cycle, 22,384,750,592 bytes, written 2026-12-29 01:18 UTC, streamed 22:38–22:42 UTC. Its size matched; no checksum was compared |
| Reference | DIME v4.0, 2024 |
| Live model, before and after | `20261220T220707Z` at 2026-12-29 22:37 UTC and at 2026-12-30 04:00 UTC |
| Labellers | First `deepseek-ai/DeepSeek-V4-Flash`, second `Qwen/Qwen3-235B-A22B-Instruct-2507`, third `zai-org/GLM-5.3`, on DeepInfra, with prompt `adjudicate_v1` and `APPLY_CONFIDENCE` 0.8 |
| Adjudication's labellers | Qwen3-235B, GLM-5.3, and `nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B` settling |
| Seeds | 1 (first sample), 2 (each variant's), 3 (adjudication) |
| Labels' cost | About $4.05, timing included. DeepInfra may also have billed requests that timed out |

Every interval is a 95% Wilson interval (`join_check.wilson`). An unsure label counts as neither right
nor wrong, and every share is out of the whole group, unsure included.

## Headline

- **Most of the misses are ours, not DIME's.** Of 400 sampled pairs of top donors' keys that DIME joins
  and fundlens does not, 259 (64.8%) are one person and 87 (21.8%) are DIME's error.
- **Most of the "wrong" joins are DIME's error, not ours.** Of 400 sampled pairs fundlens joins and
  DIME does not, 228 (57.0%) are one person and 67 (16.8%) are not. With 105 (26.2%) unsure, this
  figure is weak.
- **Re-clustering cuts apart people it should not.** It parted 157 of the 600 sampled misses, and 112 of
  them (71.3%) are one person. Of the 64 that linkage had scored as a match directly, 62 are.
- **Neither model change passes.** Middle names, name frequency and both together are each a **drop**:
  what they join is right about two times in three, but what they separate is right 31% to 41% of the
  time. The second figure is weak: 37% to 49% of those labels are unsure.
- **Adjudication is a leave, and the answers that would change a donor are mostly unconfirmed.** Its
  merges match the labels 96.7% of the time and its splits 89.1%, but most only confirm what is there.
  Of the 16 answers in the sample that would change a donor, 4 match, 5 do not and 7 are unsure.
- **`fundlens adjudicate` cannot choose its candidates over every cycle.** A join in it runs as a nested
  loop over 34 million keys and 4.3 million pairs, and does not finish (step 5).

## Step 1: the first sample

`sample.py`, seed 1. 2024 holds 5,674,436 contributor keys, all in a live cluster, 4,283,062 of them with
a reference label.

| Group | Population (pairs) | Drawn |
| --- | --- | --- |
| `wrong`: joined, two reference labels | 423,357, of which 2,990 in clusters of more than 50 keys, not drawn from | 400 |
| `missed_top`: one reference label in the top 10,000, not joined | 103,284 | 400 |
| `missed_rest`: any other reference label, not joined | 116,707 | 200 |
| `control`: joined, one reference label | 2,016,416 | 200 |

Pairs were taken in the order of a seeded hash, passing over a cluster already drawn (or a reference
label, in the missed groups). So a share is neither per pair nor per donor: a donor with many such pairs
is likelier to be drawn, and counts once. This holds for step 4's shares too. The 1,200 hold 1,196
distinct pairs. A labeller was shown each key's own 2024 record: name, place, employer, occupation, count
and dollars.

## Step 2: whose error

`label.py`. Each labeller was timed on 20 of these pairs first, with no invalid reply:

| Labeller | 20 pairs: p50 / p95, cost | First sample: requests, tokens in / out, cost |
| --- | --- | --- |
| DeepSeek V4 Flash | 1.2 s / 2.0 s, $0.0010 | 1,176, 606,646 / 67,358, $0.045 |
| Qwen3-235B | 2.0 s / 4.3 s, $0.0017 | 1,176, 627,978 / 77,385, $0.099 |
| GLM-5.3 | 8.0 s / 117.6 s, $0.0905 | 241, 125,826 / 468,291, $1.201 |

The first two labellers agreed on 953 of 1,200 pairs, 79.4% (77.0% to 81.6%); GLM-5.3
settled the rest. No reply was invalid. **The check on the labellers held:** they called 198 of 200
`control` pairs one person. That bounds one direction only: it does not show how often they call two
people one.

| Group | First two agreed | One person | Two people | Unsure |
| --- | --- | --- | --- | --- |
| `wrong` | 288 of 400, 72.0% | **228, 57.0% (52.1 to 61.8)** | 67, 16.8% (13.4 to 20.7) | 105, 26.2% |
| `missed_top` | 322 of 400, 80.5% | 259, 64.8% (59.9 to 69.3) | **87, 21.8% (18.0 to 26.1)** | 54, 13.5% |
| `missed_rest` | 149 of 200, 74.5% | 120, 60.0% (53.1 to 66.5) | **37, 18.5% (13.7 to 24.5)** | 43, 21.5% |
| `control` | 194 of 200, 97.0% | 198, 99.0% (96.4 to 99.7) | 0 (0 to 1.9) | 2, 1.0% |

DIME's error is in bold. `wrong`'s unsure share is over 25%, so its figure is weak. In November a hand
sample of 100 wrong pairs found 79 to be DIME's error (70.0% to 85.8%). Of the 295 `wrong` pairs with a
definite label here, 228 are, 77.3% (72.2% to 81.7%). The two draws differ: `diagnose` may take several
pairs from one cluster, and a key paired with itself.

The missed groups by cause, in the live working file:

| Cause | Group | Pairs | One person (ours) | Two people (DIME's) | Unsure |
| --- | --- | --- | --- | --- | --- |
| Never compared | `missed_top` | 195 | 113, 57.9% (50.9 to 64.7) | 46, 23.6% (18.2 to 30.0) | 36 |
| | `missed_rest` | 115 | 52, 45.2% (36.4 to 54.3) | 28, 24.3% (17.4 to 32.9) | 35 |
| Scored too low | `missed_top` | 152 | 95, 62.5% (54.6 to 69.8) | 40, 26.3% (20.0 to 33.8) | 17 |
| | `missed_rest` | 74 | 57, 77.0% (66.3 to 85.1) | 9, 12.2% (6.5 to 21.5) | 8 |
| Cut in re-clustering | `missed_top` | 53 | 51, 96.2% (87.2 to 99.0) | 1, 1.9% (0.3 to 9.9) | 1 |
| | `missed_rest` | 11 | 11, 100% (74.1 to 100) | 0 (0 to 25.9) | 0 |
| Split afterwards; not chained | both | 0 | | | |

A cause says why the two keys are not joined directly. Two keys can also be joined through others: 19 of
the never-compared pairs and 74 of those scored too low were in one component before re-clustering, so
re-clustering parted them too (`asides.py`). That makes 157 missed pairs it parted: 112 one person
(71.3%), 30 two people, 15 unsure. Of the 64 it cut directly, 38 carry the same first name on both keys.

## Step 3: the baseline and three variants

`train.py`, then `compare.py`. Each was trained on 2024's keys alone, with production's thresholds (0.9
and 0.95), cap and seeds, and no overrides or adjudications. 1,034,773 keys (18.2%) carry a middle name.
DIME's precision and recall are context only, since step 2 shows how often DIME is wrong.

| | Precision / recall | Top 10,000 | Edges | Clusters | Wall time | Peak memory |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline | 0.8093 / 0.9138 | 0.9738 / 0.8006 | 3,464,841 | 3,996,175 | 688 s | 9.93 GiB |
| `middle` | 0.8077 / 0.9152 | 0.9731 / 0.8024 | 3,470,677 | 3,993,717 | 861 s | 11.03 GiB |
| `frequency` | 0.8182 / 0.9218 | 0.9767 / 0.8051 | 3,497,715 | 3,993,266 | 918 s | 12.65 GiB |
| `both` | 0.8161 / 0.9231 | 0.9761 / 0.8069 | 3,502,262 | 3,990,489 | 987 s | 13.62 GiB |

How many of the first sample's pairs each one joins (`all` includes the unsure):

| | `wrong`: all / one person / two people | `missed_top`: all / one / two | `missed_rest`: all / one / two | `control`: all |
| --- | --- | --- | --- | --- |
| Out of | 400 / 228 / 67 | 400 / 259 / 87 | 200 / 120 / 37 | 200 |
| Live | 400 / 228 / 67 | 0 / 0 / 0 | 0 / 0 / 0 | 200 |
| Baseline | 326 / 214 / 48 | 135 / 117 / 6 | 46 / 36 / 4 | 198 |
| `middle` | 326 / 215 / 47 | 138 / 119 / 6 | 49 / 39 / 4 | 198 |
| `frequency` | 297 / 209 / 39 | 149 / 129 / 9 | 60 / 50 / 3 | 199 |
| `both` | 301 / 213 / 38 | 154 / 133 / 9 | 62 / 51 / 4 | 199 |

The baseline is not the live model: the two treat 943 of the 1,200 pairs alike, 78.6% (76.2% to 80.8%).
The live row is fixed by how the sample was drawn, so only the other four compare with one another. On
these labels name frequency looks better than the baseline on balance: it joins 9 fewer `wrong` pairs of
two people and 26 more missed pairs of one person, against 5 fewer `wrong` pairs of one person and 2 more
missed pairs of two. Step 4's fresh sample, which
the rule reads, does not bear that out for what it separates.

`middle` changes little. Two likely reasons, neither tested: only 18.2% of keys carry a middle name, so
most pairs have none to compare; and training learned that 13% of one person's pairs of keys carry
different middle names (`asides.py`), so a different one costs a pair little.

## Step 4: what each variant changed

`changed.py`, seed 2, against the baseline, over every pair of 2024 keys. 200 pairs a direction, at most
one a cluster.

| Variant | Direction | Pairs (clusters) | Right | Wrong | Unsure | First two agreed |
| --- | --- | --- | --- | --- | --- | --- |
| `middle` | Newly joined | 15,401 (3,248) | 143 of 200, 71.5% (64.9 to 77.3) | 21 | 36 | 152 |
| | Newly separated | 3,587 (798) | 82 of 200, 41.0% (34.4 to 47.9) | 45 | 73 | 125 |
| `frequency` | Newly joined | 77,326 (28,965) | 129 of 200, 64.5% (57.7 to 70.8) | 23 | 48 | 145 |
| | Newly separated | 93,130 (23,435) | 62 of 200, 31.0% (25.0 to 37.7) | 47 | 91 | 108 |
| `both` | Newly joined | 87,957 (31,194) | 133 of 200, 66.5% (59.7 to 72.7) | 23 | 44 | 149 |
| | Newly separated | 89,699 (23,089) | 61 of 200, 30.5% (24.5 to 37.2) | 42 | 97 | 102 |

Two limits on these figures:

- **The separations' figures are weak.** Their unsure shares are 36.5%, 45.5% and 48.5%, all over 25%,
  and the rule counts unsure as not right.
  Among the definite labels, more separations were right than wrong for every variant: 82 to 45, 62 to
  47, and 61 to 42.
- **`both` is not a second opinion on `frequency`.** The two make nearly the same changes: 180 of
  `both`'s 200 joins and 191 of its 200 separations are in `frequency`'s sample too
  (`asides.py`).

## Step 5: adjudication

`adjudication.py`, seed 3. Over every cycle, 109,538 clusters and 4,264,449 pairs reach the $50,000
minimum, before the score band is applied. Of 10,000 pairs taken at random, 302 (3.0%, 2.7 to 3.4) are in
the band. 100 clusters and 100 pairs in the band were drawn.

Adjudication's model, DeepSeek V4 Flash, gave a confident answer to all 200: none was unsure or under 0.8.
Its three labellers, none of them its model, called 92 one person, 100 two people and 8 unsure; the
first two agreed on 178 of 200, 89.0% (83.9% to 92.6%).

| Answer | All | Clusters | Pairs |
| --- | --- | --- | --- |
| Merge, labelled one person | **87 of 90, 96.7% (90.7 to 98.9)**, 1 unsure | 86 of 87, 98.9% (93.8 to 99.8) | *1 of 3, 33.3% (6.1 to 79.2), 1 unsure* |
| Split, labelled two people | **98 of 110, 89.1% (81.9 to 93.6)**, 7 unsure | *3 of 13, 23.1% (8.2 to 50.3), 6 unsure* | 95 of 97, 97.9% (92.8 to 99.4) |

Only the two cells in italics change a donor: a cluster called a merge stays whole, and a pair called a
split stays apart. Together they match on 4 of 16, 25.0% (10.2% to 49.5%), with 5 contradicted and 7
unsure. The spec's rule reads the bold cells, so it does not see this; 16 is few, but the whole interval
is under 50%.

**`adjudicate.select` does not finish on this file.** It ran for 2 h 35 min, at two to five cores, and was
stopped. `_band_pairs` joins keys to pairs on `cluster_id IN (cluster_a, cluster_b)`, and DuckDB runs an
OR of two equalities as a nested loop. In a one-off test, not kept, on 400,000 made-up keys, its time
doubled with the number of pairs, to 42 s at 8,000 pairs, where one lookup in the union of the two columns
gave the same keys in 0.02 s. `_records`, which runs after it and so was probably never reached, joins the
same way. It worked in November over 2024 alone (112,865 pairs). The spike calls the same functions on
10,000 pairs at a time, in the sample's order, until 100 are in the band: the sample it would have drawn
from the whole. That took about four minutes.

## Verdicts

By the spec's rule (§4 step 6), fixed before any result.

| Change | Verdict | Why |
| --- | --- | --- |
| Middle names | **Drop** | Separations right 41.0% (34.4 to 47.9): the upper end is under 50% |
| Name frequency | **Drop** | Separations right 31.0% (25.0 to 37.7): the upper end is under 50% |
| Both together | **Drop** | Separations right 30.5% (24.5 to 37.2): the upper end is under 50% |
| Adjudication | **Leave** | Merges match 96.7%, splits 89.1%: splits miss the 90% that `build` needs, and both are over the 75% that `drop` needs |

## Proposed tickets

None is created. Accept or reject each.

1. **Stop re-clustering from cutting one person apart.** 112 of the 157 sampled misses it parted were one
   person, and 62 of the 64 that linkage had matched directly. Find which rule cuts them (the 200-key cap
   or the first-name veto), and measure a change on these labels. *Done in NEU-3434: no change passed
   (`docs/spikes/reclustering-cuts.md`).*
2. **Make `fundlens adjudicate` finish over every cycle.** Replace the two OR joins in `_band_pairs` and
   `_records` with equality joins. Nothing can be adjudicated on the current working file until then.
3. **Compare pairs the blocking rules never put together.** 165 of the 310 never-compared misses were one
   person. It needs its own measurement of what another rule adds in pairs, time and memory.
4. **Move `JOIN_CHECK_SECOND_MODEL`'s default off `Qwen/Qwen3.8-Max`, which hangs.**
   `Qwen/Qwen3-235B-A22B-Instruct-2507` answered every request here, with no invalid reply.
5. **What NEU-3138 needs before its join check runs again:** ticket 4, and better matching than today's.
   None of the three variants is one, so a rerun now would measure the same joins. Ticket 1 comes first.
6. **Do not let one model's answer change a donor.** 4 of the 16 answers that would change one matched the
   labels. For example, apply a pair's merge or a cluster's split only when a second model agrees. This
   comes before adjudication is run again, whatever becomes of ticket 2.

## Departures from the spec

- The scripts are in `docs/spikes/neu-3101/`. The spec first said `scripts/spikes/neu-3101/`, and was
  corrected in this pull request: `scripts/**` is copied into
  the production image and watched for deploys, so merging them there would have redeployed production.
- Bronze `indiv` for 2024 was read from `fundlens-data` too: `validate.label` needs it.
- Adjudication's candidates were drawn in rounds, not by one call of `adjudicate.select` (step 5).
- Requests got 600 s, not `adjudicate`'s 120 s, for the last GLM-5.3 label: it took 166 s to answer one
  candidate, and had timed out on it in every earlier attempt.
- `moonshotai/Kimi-K2.6`, the first choice to settle adjudication's labels, did not answer 20 requests in
  330 s and was replaced by Nemotron, which took 12 s.

## How to re-run

1. Put `SPIKE_R2_ENDPOINT`, `SPIKE_DATA_ACCESS_KEY_ID` and `SPIKE_DATA_SECRET_ACCESS_KEY` (read only, on
   `fundlens-data`), `SPIKE_LABELS_ACCESS_KEY_ID` and `SPIKE_LABELS_SECRET_ACCESS_KEY` (read and write, on
   `fundlens-labels`), and `DEEPINFRA_API_KEY` in `~/.config/fundlens/neu-3101.env`, mode 600.
2. Stream `/data/fundlens/resolution/resolve.duckdb` from the worker on vm-01 to
   `live/resolution/resolve.duckdb` on the volume `fundlens-neu-3101`, with no job running there. Its
   model must be `common.LIVE_MODEL`.
3. Run, in order, each as `task spike:neu-3101 -- <script>`:

```text
fetch.py
sample.py
label.py first
train.py baseline            # then middle, frequency, both
changed.py draw middle       # then label middle; the same for frequency and both
compare.py
asides.py
adjudication.py draw
adjudication.py label nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B
```

A labelling run that stops with "run this again" kept every label it was given. The labels in the bucket
are reused, so a re-run on the same inputs asks only for what is missing. The target limits the container
to four of the machine's eight cores; the variants above were trained before that limit, on six.

The volume and the credentials file are deleted, and the two R2 tokens revoked, after this is merged.
