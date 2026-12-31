---
status: accepted
---

# State and federal giving is joined under one donor, once a labelled sample of the joins reaches 95% precision

One person's federal and state giving on one page is what fundlens can offer that nobody else does free. It is also where a wrong match does most harm: it puts one person's money under another's name, across two regulators, where no single filing would show the mistake.

Federal resolution is scored against DIME by FEC ids (ADR-0009). A state's gifts have no FEC ids, so that score says nothing about them.

**One `donor_id` space, one crosswalk and the live federal model serve every jurisdiction.** The contributor key is a name, ZIP5, employer and occupation, with no jurisdiction in it, so the same string is the same key wherever it was filed.

**A state's donors are public only after a labelled sample of its joins to federal donors reaches 95% precision.** About 400 pairs, half joined and half just under the threshold, weighted to common names and large totals. Two language models by different developers each label every pair, neither told what the other or linkage said, and a third settles those they do not agree on. No person labels any. The labels are kept in the private bucket, so the check can be repeated, and never in the repo, which is public: they are judgements about named private people. Only counts are published. Until it passes, the state's gifts carry no `donor_id` and its pages list no donors.

Rejected: the federal figure as the pass mark (about 0.81, but against DIME's own imperfect clusters, so not comparable with a hand label, and as a bar it would allow nearly one wrong join in five); joining only identical keys (almost no wrong joins, and most people with two spellings stay split); a model per state (too few labels to train one, and donors could not cross); no check; a person labelling part of the sample, as this decision first had it (changed 2026-12-29, before any check had run): every state and every raised threshold would need a sitting of hand labels, which is the work fundlens exists to remove.

## Amendment, 2026-12-30: the join guard (NEU-3450)

Massachusetts 2024 failed twice, at 77.0% and, on exact joins alone, 92.0%. Of the 47 joins its two samples labelled two people, 39 went to a donor whose keys hold more than one middle initial: probably several people merged into one, to whom even an exact key is a wrong join. No threshold fixes that.

**So a state's key joins a donor only when the donor looks like one person.** The donor's keys, with the joining key, hold at most one distinct middle initial; and a key the crosswalk does not hold joins only a donor that already had a key of its first name, last name and ZIP5. The trial and the real run apply the same rule (`src/fundlens/resolve/join_guard.py`), so what is checked is what is published.

**A refused key's gifts in that state carry no `donor_id`**, whether linkage or the crosswalk would have joined it. A key the crosswalk holds keeps its donor there and on federal gifts, since one key has one donor in every jurisdiction. A new key is kept out of the crosswalk and judged again at the next run. The rule covers a state's own donors too: after the first real run the crosswalk cannot tell them from federal ones.

The rule was found by reading the two failed samples, where the joins it keeps were 97.2% one person (210 of 216), so that figure is not a pass. It is measured once, on a fresh sample that holds no key of the earlier ones. **On a pass**, the state's donors are published at that threshold. **On a fail**, no second rule and no second sample is tried: Tom decides whether to publish the state's donors on their own, not joined to federal ones.

**Outcome, 2026-12-31:** it passed on the fresh sample, 97.5% of 200 joined pairs (94.3 to 98.9), and Massachusetts' donors were published at a state threshold of 0.95 the same day (NEU-3138).

Rejected: splitting the federal donors that hold several middle initials (the deeper fix, but it changes live donors and needs its own measurement and a `resolve --full`); letting every exact key join (84 of 97 one person where the donor holds several initials); a refused linked key as a donor of its own (two behaviours for one refusal, and refused keys would need clustering among themselves).

## Consequences

- Some of a state's gifts have no donor, even once its donors are public: precision is bought with recall here too.
- If a sample fails, the threshold for joining a state key to a federal donor goes up and more real donors stay split. Precision is bought with recall, deliberately. Amended 2026-12-30 (NEU-3438): not enough by itself. Massachusetts 2024 failed at 0.95 and again at 1, exact joins alone, so after a failure the state's donors wait for better matching (`docs/runbooks/massachusetts.md`, *The join check*).
- Every new state needs its own sample.
- 400 pairs tell 95% from 85%, not 95% from 97%. The methodology page gives the figure with its sample size.
- The labels have no human check, so an error all three models share does not show in the figure. How often the first two agreed is recorded with it in the runbook's Log, and the methodology page says models did the labelling.
- Spec: `docs/specs/fundlens-state-foundation-first-state-project-spec.md` §8.
