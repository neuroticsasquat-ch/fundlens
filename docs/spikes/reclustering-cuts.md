# Which rule cuts one person into several donors, and whether another would not

Measured for [NEU-3434](https://linear.app/neuroticsasquatch/issue/NEU-3434) on 2026-12-30 UTC, to the
spec `docs/specs/NEU-3434-recluster-cuts.md`. **No person checked any label here.** Three language models
gave them, and three models can share a blind spot. Nothing under `src/` or `tests/` changed, and
production was only read.

The document holds counts and shares alone. The samples and labels name private individuals and are in
the private bucket `fundlens-labels`, under `spike=neu-3101/` and `spike=neu-3434/`.

| What | Value |
| --- | --- |
| Run | 2026-12-30 18:03 to 21:37 UTC, kumadrome (8 CPUs, 30 GB), one container limited to 2 CPUs and 8 GB except where § Departures says, DuckDB 2.0.1 |
| Code | `main` at `f46d082`; scripts in `docs/spikes/neu-3434/`, over `docs/spikes/neu-3101/`'s |
| Working file | The worker's `resolve.duckdb`, every cycle, 22,384,750,592 bytes, written 2026-12-29 01:18 UTC, streamed 18:03–18:07 UTC: the size and write time NEU-3101 recorded, so its causes still hold. No checksum was compared |
| Cycle of the samples | 2024, silver build `20261224T130946Z` |
| Live model, before and after | `20261220T220707Z` at 18:03 and at 21:20 UTC |
| Labellers | First `deepseek-ai/DeepSeek-V4-Flash`, second `Qwen/Qwen3-235B-A22B-Instruct-2507`, third `zai-org/GLM-5.3`, on DeepInfra, with prompt `adjudicate_v1` and `APPLY_CONFIDENCE` 0.8 |
| Seeds | 1 (NEU-3101's first sample, reused), 4 (the fresh sample) |
| New labels' cost | $0.71, timing included |

Every interval is a 95% Wilson interval (`join_check.wilson`). An unsure label is neither right nor
wrong, and every share is out of the whole group, unsure included.

## The rules fixed before any result

Copied from the spec, committed in `67850ae` before any script ran.

**The rank** of a candidate, on NEU-3101's labels: one-person parted pairs joined, minus two-people parted
pairs joined, minus one-person `control` pairs separated. Highest wins; a tie goes to the candidate listed
earlier; a score not above zero is not ranked.

**The pass rule**, on a fresh sample of what the winner changes, with no runner-up:

- **Joins:** at least 90% of the sampled newly joined pairs are labelled one person, and the interval's
  lower end is at 85% or more.
- **Separations:** more of the sampled newly separated pairs are labelled two people than one person; or
  the candidate newly separates fewer than 1,000 pairs in all.
- At least 1,000 pairs are newly joined in 2024.

## Headline

- **The veto makes most of the cuts, and for one person usually over a third key's name.** Of 111
  one-person pairs parted, the veto parts 88: 57 over a third key's first name and 31 over their own two.
  The cap alone parts the other 23, and it also stands in the way of 12 of the 88.
- **No change passes, and the rule is unchanged.** The best candidate mended 42 of the 111 and joined no
  sampled pair of two people. But of 200 fresh pairs it newly joins, 53 are one person: 26.5% (20.9% to
  33.0%), against the 90% it needed.
- **The parted pairs are no fair sample of what a change joins.** They were drawn from pairs DIME calls one
  person. Of the newly joined pairs DIME can judge, about two in three, it calls 24.7% one person.

## Step 1: the replay

`extract.py`, then `replay.py baseline`: `cluster.recluster` with production's cap (200) and cluster
threshold (0.95).

118,692 components (1,315 oversized, 118,633 inconsistent) into 456,624 pieces; largest 112,252 → 200. It
took 375 s and peaked at 7.15 GiB. No cluster holds a vetoed pair or passes the cap.

Of NEU-3101's 157 parted pairs, the replay parts 156. It joins the other, a pair of one person, so the
weekly `attach` parted that one, not `recluster`; it is left out below.

| Parted pairs | Pairs | One person | Two people | Unsure |
| --- | --- | --- | --- | --- |
| Joined by the replay (parted by `attach`) | 1 | 1 | 0 | 0 |
| Parted by the replay | 156 | 111 | 30 | 15 |
| All | 157 | 112 | 30 | 15 |

## Step 2: which rule parts them

`attribute.py`. Each pair's component was re-clustered again with the cap lifted, with the veto lifted,
and with both.

| What joins the pair | Pairs | One person | Two people | Unsure |
| --- | --- | --- | --- | --- |
| Lifting the cap alone | 25 | 23 | 1 | 1 |
| Lifting the veto alone | 102 | 76 | 17 | 9 |
| Either alone | 1 | 0 | 0 | 1 |
| Only lifting both | 28 | 12 | 12 | 4 |
| All | 156 | 111 | 30 | 15 |

The veto's 130 pairs (lifting it alone, or only lifting both), by whether the two keys' own first names are
a vetoed pair. If not, it was a third key's name, which reached its piece through a **bridge key** (no first
name, or one letter), through a **nickname pair**, or neither (names merely close). That last split is read
at the first union the veto refused on any path between the two keys' final pieces, as the spec has it, so
in a large component it may describe a refusal some way from the pair.

| | Pairs | One person | Two people | Unsure |
| --- | --- | --- | --- | --- |
| **Directly cut** (linkage matched the two keys): cap | 15 | 15 | 0 | 0 |
| Veto, a third key's name, through a nickname pair | 30 | 28 | 1 | 1 |
| Veto, a third key's name, through a bridge key | 14 | 14 | 0 | 0 |
| Veto, a third key's name, neither | 5 | 5 | 0 | 0 |
| **Chained** (joined only through others): cap, or either | 11 | 8 | 1 | 2 |
| Veto, own names | 65 | 31 | 27 | 7 |
| Veto, a third key's name, through a nickname pair | 11 | 7 | 0 | 4 |
| Veto, a third key's name, through a bridge key | 2 | 1 | 1 | 0 |
| Veto, a third key's name, neither | 3 | 2 | 0 | 1 |

- **Among matched pairs, the veto never refused the two keys' own names.** All 49 it parted were over a
  third key's, and the cap parted the other 15. That is how 38 of the 64 could carry one first name on
  both keys.
- **Where the two keys' own names are a vetoed pair, the labels disagree:** 31 one person, 27 two people.
- **The nickname pair is the commonest way in**, 35 of the 57. The veto is not transitive: JACK and JOHN
  may share a cluster, and JOHN and JONATHAN, but not JACK and JONATHAN, so whichever joins JOHN first
  keeps the other out.
  Read instead at the refused edge between a directly cut pair's own two keys, the split is much the same:
  28 through a nickname pair, 12 through a bridge key, 8 neither, and 16 refused there by the cap.

The spec supposed that match probabilities pile up at the top, so that "strongest first" is mostly key
order. Half of that holds. In the pairs' 152 components (median 211.5 keys, 80 of them over the cap) only
0.6% of the edges carry their component's top score. But 99.94% tie with another edge: over all the
offending components, 40,564,664 joining edges carry 923 distinct scores (`scores.py`).

## Step 3: the candidates

`replay.py <candidate>`. No cluster of any candidate holds a vetoed pair or passes its cap.

| Candidate | Edges taken | Pieces | Largest cluster | Wall time | Peak memory |
| --- | --- | --- | --- | --- | --- |
| Replay | Strongest first | 456,624 | 200 | 375 s | 7.15 GiB |
| `same_name_first` | Of equal scores, the same first name first | 456,624 | 200 | 386 s | 7.18 GiB |
| `same_name_before_all` | Every same-name edge first | 454,150 | 200 | 403 s | 7.20 GiB |
| `bridges_last` | Edges with a bridge key last | 454,951 | 200 | 393 s | 7.19 GiB |
| `both_orders` | Same name, then other full names, then bridge keys | 453,184 | 200 | 392 s | 7.18 GiB |
| `cap_500` | Strongest first, cap 500 | 456,247 | 500 | 359 s | 7.15 GiB |
| `cap_1000` | Strongest first, cap 1,000 | 456,244 | 532 | 374 s | 7.15 GiB |

The two caps leave 59 of the components whole, counted here as a piece each.

`same_name_first` changes nothing: no score is shared by a same-name edge and another edge (`scores.py`),
since the score is made from the first-name level among others. It joined 0 of the 57, so its second form was built,
as the spec has it. Step 2 gave the cap 23 one-person pairs, over the 10 the two caps needed.

## Step 4: NEU-3101's labels, and the rank

`rank.py`, against the replay, over 2024's keys. The replay parts 111 pairs of one person and 30 of two,
and keeps all 200 `control` pairs and 397 of the 400 `wrong` ones.

| Candidate | One-person parted pairs joined, of 111 | Two people, of 30 | Unsure, of 15 | `control` separated, of 200 | `wrong` separated, of 397 | Score |
| --- | --- | --- | --- | --- | --- | --- |
| `same_name_before_all` | 42, 37.8% (29.4 to 47.1) | 0 (0 to 11.4) | 3 | 0 (0 to 1.9) | 1, unsure (0.0 to 1.4) | **42** |
| `both_orders` | 39, 35.1% (26.9 to 44.4) | 0 (0 to 11.4) | 3 | 0 (0 to 1.9) | 1, unsure (0.0 to 1.4) | 39 |
| `cap_500` | 23, 20.7% (14.2 to 29.2) | 1, 3.3% (0.6 to 16.7) | 2 | 0 (0 to 1.9) | 0 (0 to 1.0) | 22 |
| `cap_1000` | 23, 20.7% (14.2 to 29.2) | 1, 3.3% (0.6 to 16.7) | 2 | 0 (0 to 1.9) | 0 (0 to 1.0) | 22 |
| `bridges_last` | 7, 6.3% (3.1 to 12.4) | 0 (0 to 11.4) | 1 | 0 (0 to 1.9) | 0 (0 to 1.0) | 7 |
| `same_name_first` | 0 (0 to 3.3) | 0 (0 to 11.4) | 0 | 0 (0 to 1.9) | 0 (0 to 1.0) | 0, not ranked |

What each changes over all of 2024, and DIME's view of it, for context only: NEU-3101 found DIME wrong
often.

| Candidate | Newly joined pairs (clusters) | Newly separated | Of the joins DIME can judge, one person | Precision / recall | Top 10,000 |
| --- | --- | --- | --- | --- | --- |
| Replay | | | | 0.8100 / 0.9017 | 0.9831 / 0.7598 |
| `same_name_before_all` | 55,809 (3,862) | 24,130 (2,450) | 8,904 of 36,003, 24.7% | 0.8052 / 0.9035 | 0.9839 / 0.7650 |
| `both_orders` | 54,842 (3,876) | 23,676 (2,424) | 8,213 of 35,120, 23.4% | 0.8052 / 0.9032 | 0.9839 / 0.7643 |
| `cap_500` | 21,214 (130) | 254 (8) | 6,838 of 13,339, 51.3% | 0.8084 / 0.9047 | 0.9833 / 0.7752 |
| `cap_1000` | 21,660 (130) | 202 (8) | 6,838 of 13,559, 50.4% | 0.8083 / 0.9047 | 0.9833 / 0.7752 |
| `bridges_last` | 7,174 (665) | 5,010 (455) | 1,241 of 3,994, 31.1% | 0.8098 / 0.9018 | 0.9839 / 0.7602 |

## Step 5: the winner's fresh sample

`fresh.py`, seed 4: 200 pairs `same_name_before_all` newly joins and 200 it newly separates, at most one a
cluster. Each labeller was timed on 20 pairs first; no reply of any was invalid.

| Direction | One person | Two people | Unsure | First two agreed |
| --- | --- | --- | --- | --- |
| Newly joined | **53 of 200, 26.5% (20.9 to 33.0)** | 45, 22.5% (17.3 to 28.8) | 102, 51.0% (44.1 to 57.8) | 96, 48.0% |
| Newly separated | 55 of 200, 27.5% (21.8 to 34.1) | **97, 48.5% (41.7 to 55.4)** | 48, 24.0% (18.6 to 30.4) | 150, 75.0% |

| Pass rule | Found | Met |
| --- | --- | --- |
| Joins at least 90% one person, lower end at least 85% | 26.5%, lower end 20.9% | **No** |
| Separations two people more often than one | 97 to 55 | Yes |
| At least 1,000 pairs newly joined | 55,809 | Yes |

The joins' figure is weak, with 51.0% unsure. It does not decide the verdict: leaving the unsure out, 53 of
98 are one person, 54.1% (44.2% to 63.6%), and still far from 90%.

**Why the two samples disagree.** NEU-3101's parted pairs are pairs DIME calls one person that fundlens does
not join: a chosen set, and mostly one person (71%). The fresh sample is drawn from everything the candidate
joins. DIME can judge 36,003 of those 55,809 pairs, and calls 8,904 of them (24.7%) one person. That share
counts every pair and the sample one a cluster, so the two are not the same measure, but both are low.

## Verdict

**The rule is unchanged**: edges strongest first, ties in key order, a cap of 200. ADR-0010 is amended with
this. NEU-3445, which would have checked production under a changed rule, has nothing to check.

## Proposed tickets

None is created. Accept or reject each.

1. **Measure a veto that looks past the first name.** Where the two keys' own names are a vetoed pair, 31
   were one person and 27 two: the name alone does not tell them apart. Shared ZIP and employer might.
2. **Measure a nickname rule that is transitive within a cluster.** 35 of the 57 pairs lost to a third
   key's name were lost through a nickname pair. This changes what a vetoed pair is, which this ticket left
   out.
3. **Measure the cap on its own**, if either of those is not enough. A cap of 500 won back 23 of the 111 and
   changes only 130 clusters, but of the joins DIME can judge it calls only half one person. It had no fresh sample.

For any of them, choose the candidate on a sample of what it changes, not on missed pairs.

**For NEU-3138:** no change here passed, so the federal donors stand as they were, and running its join
check again now would measure the same joins as before.

## Departures from the spec

- **Smaller limits.** The spec gave the container 24 GB and 4 CPUs, half of an 8-core machine and most of
  its 30 GB. A first replay under them made the machine too slow for the other work on it and was
  stopped. Everything after ran under 8 GB and 2 CPUs, paused whenever the machine's disk or memory was
  under pressure, so wall times may include a pause. `prepare.py` had already run under the larger limits.
- **One extract, not the whole copy each time.** `extract.py` takes the offending components, the only ones
  re-clustering rebuilds: 3,327,840 of 34,077,067 keys. Its 118,692 components, those keys and their
  40,564,664 joining edges are the counts `recluster` itself logged on the whole copy.
- **A third key's name is read at the first union the veto refused** on a path between the two pieces, not
  at the first refused for any reason: a union the cap refused has no conflicting name.
- `rank.py` also counts how many of each candidate's joins DIME calls one person, to explain step 5. It was
  added after step 5's result and changed no rank or verdict.

## How to re-run

1. Put `SPIKE_R2_ENDPOINT`, `SPIKE_DATA_ACCESS_KEY_ID` and `SPIKE_DATA_SECRET_ACCESS_KEY` (read only, on
   `fundlens-data`), `SPIKE_LABELS_ACCESS_KEY_ID` and `SPIKE_LABELS_SECRET_ACCESS_KEY` (read and write, on
   `fundlens-labels`), and `DEEPINFRA_API_KEY` in `~/.config/fundlens/neu-3434.env`, mode 600.
2. Stream `/data/fundlens/resolution/resolve.duckdb` from the worker on vm-01 to
   `live/resolution/resolve.duckdb` on the volume `fundlens-neu-3434`, with no job running there. Its
   model must be NEU-3101's `common.LIVE_MODEL`.
3. Run, in order, each as `task spike:neu-3434 -- <script>`:

```text
prepare.py
extract.py
replay.py baseline
attribute.py
replay.py same_name_first    # then same_name_before_all, bridges_last, both_orders, cap_500, cap_1000
rank.py
scores.py
fresh.py draw same_name_before_all
fresh.py time same_name_before_all
fresh.py label same_name_before_all
```

The labels in the bucket are reused, so a re-run on the same inputs asks only for what is missing.

The volume and the credentials file are deleted, and the two R2 tokens revoked, after this is merged.
