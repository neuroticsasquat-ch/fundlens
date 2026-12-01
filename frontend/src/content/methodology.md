# Methodology

fundlens is built from the Federal Election Commission's public bulk data. This page says what goes
in, how money is counted, how individual donors are resolved, and how well that resolution scores
against an independent reference.

## Data sources and cycles

Every figure comes from the FEC's bulk data files for each two-year cycle: committees, candidates,
the links between candidates and their committees, contributions from individuals, contributions
from committees to candidates, and other committee transactions. The current cycle is rebuilt every
week from fresh downloads; earlier cycles are built once.

Only itemized contributions appear. A committee has to itemize a contributor once their gifts pass
$200, so most smaller gifts are in a committee's reported totals but not in this data.

{{cycles}}

## Earmarks are counted once

A gift made through a conduit such as ActBlue or WinRed is reported twice: once by the conduit,
which passes it on, and once by the campaign that receives it. fundlens counts it once, as the
recipient reported it, and records the conduit alongside it. This is the convention FEC.gov and
OpenSecrets follow, so a conduit is never a race's top recipient and totals reconcile with theirs.
Money given to a conduit itself, such as a tip to ActBlue, counts to the conduit.

The same rule keeps joint fundraising from counting twice. A joint fundraising committee's transfers
to its participants are committee money, shown apart from individual contributions. The memo lines
in which a participant names the people behind a transfer help resolve donors, but are never added
to any total. Where the joint committee itemized a gift itself, the money is counted there;
where it did not, the money appears only as the joint committee's transfer.

## Self-funding

A candidate's own money, including loans to their campaign, is shown as self-funding on the
candidate. It is not counted as an individual contribution, and a candidate is never listed as
their own top donor.

## The seat calendar

Races come from a calendar of every seat up in a cycle, not from whatever candidates filed for:
every House district under the apportionment in force, the delegate seats (the District of
Columbia, Puerto Rico, American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin
Islands), the Senate class up that cycle and any special elections, and the presidency every fourth
year. A candidate attaches to a seat by the office, state and district they filed for. A filing that
matches no seat is set aside for review; it never creates a race.

## How donors are resolved

The FEC gives committees and candidates IDs, but not the people who give to them. One person can
appear as `SMITH, JOHN`, `SMITH, JOHN A MR.` and `SMITH, JON`, under different employers and
addresses. fundlens resolves them into donors in five steps.

1. **Contributor keys.** Each contribution's name, ZIP code, employer and occupation are
   normalized: names parsed and stripped of titles and suffixes, ZIP codes cut to five digits,
   common employer spellings merged, and placeholders such as "self-employed" and "retired"
   cleared. Each distinct combination is a contributor key. Resolution works on these keys rather
   than on every contribution.
2. **Probabilistic linkage.** [Splink](https://github.com/moj-analytical-services/splink) scores
   pairs of keys that share a similar-sounding surname and area, a surname, first initial and
   state, or a surname and employer, on
   how well their first names, last names, ZIP codes, cities, employers and occupations agree. Two
   first names that plainly disagree all but rule a pair out; an initial or a common nickname does
   not.
3. **Clustering.** Pairs scored as near-certain matches are joined into clusters. Clusters are
   Splink's connected components, re-clustered so that no cluster holds two first names the model
   rejects or more than 200 keys.
4. **Overrides and adjudication.** A short list of merges and splits, each checked by a person and
   kept in the public repository, is applied next. Then a language model's verdicts on ambiguous
   cases involving at least $50,000 are applied where the model was confident: two clusters with one
   surname and area that linkage scored as possible matches, or one cluster whose keys report
   different employers. The model is consulted in batches while the data is built, never when you
   load a page.
5. **The crosswalk.** Each cluster gets a permanent donor ID. A cluster keeps the ID its keys
   already carry, so donor links stay the same from week to week. When two donors turn out to be
   one, the retired ID redirects to the one that remains. IDs are never reused.

## How well it scores

{{quality}}

Resolution is scored against the Database on Ideology, Money in Politics, and Elections (DIME),
which assigns its own contributor ID to each FEC contribution: Bonica, Adam. 2024. *Database on
Ideology, Money in Politics, and Elections: Public version 4.0* [Computer file]. Stanford, CA:
Stanford University Libraries. <https://data.stanford.edu/dime>. Used under the Open Data Commons
Attribution License (ODC-BY 1.0).

fundlens matches its contributions to DIME's by the filer's own transaction IDs, so only
electronically filed contributions are scored, and the figures count pairs of contributor keys
that DIME labels. Precision is the share of the pairs fundlens puts in one donor that DIME also
puts together: when it is low, different people have been merged. Recall is the share of the pairs
DIME puts together that fundlens also does: when it is low, one person is split across several
donors.

## Outside spending

Race and candidate pages show what others spent on a race, beyond what its candidates' own
committees raised and spent. It is never a contribution and never in what a candidate raised.
There are four kinds:

- **Independent expenditures** call for a candidate's election or defeat without the campaign's
  cooperation. Committees report them, and so do people and groups that registered no committee
  (on Form 5). They come from the periodic reports. The 24- and 48-hour reports filed close to an
  election add what those do not hold: the spending of a spender whose periodic reports hold
  none, and spending since a spender's last periodic report. A row from one of them is marked an
  estimate, and is replaced when a periodic report restates it.
- **Communication costs** are what a corporation or union spent urging its own members, or its
  executives and shareholders, to vote for or against a candidate (Form 7).
- **Party coordinated expenditures** are what a party committee spent in cooperation with its own
  candidate, within a legal limit. They are always in support.
- **Electioneering communications** are broadcast ads that name a candidate shortly before an
  election without calling for a vote (Form 9), so they are for neither side. An ad naming several
  candidates is split equally among them. The FEC's file starts in 2010.

The kinds are never added up for a candidate: money for a candidate and against them point
opposite ways, and an electioneering communication points neither. A race's top outside spenders
lists each spender's spending of one kind on one candidate, on one side. A spender that is not a
committee still has a page.

## Payees

A committee reports whom it paid by name alone: FEC gives a payee no id. fundlens groups payments
by the payee's name, cleaned up the way an employer's is (legal forms such as LLC dropped, known
variant spellings joined), and does not resolve payees the way it resolves donors. A firm gets a
page that lists the committees that paid it. A person gets no page: one name can belong to several
people, and a page would present them as one. Neither does a name that names nobody, such as PETTY
CASH.

People are found through search instead, not on a page of their own. Searching a name lists, under
"Paid by committees", the names with no page that match it, and under each the committees that
paid it in each cycle, with the amount, the number of payments, and the city and state the
committee reported. One name there can be two people, and one person written two ways is two
names: the reader judges which rows are one person. That list is not indexed by search engines.

## Known limitations

- **Resolution errs in both directions.** Several people sharing a common name in one area can be
  merged into one donor, and someone who moves or changes jobs can be split into several. Check a
  donor's contributions before relying on their total.
- **Only itemized contributions.** Gifts below the itemization threshold are not in the data, so a
  campaign's itemized total is less than what it raised.
- **Scored on electronic filings only.** Contributions filed on paper cannot be matched to DIME, so
  the score rests on fewer contributions for older cycles, and on none for a cycle DIME does not
  yet cover.
- **As reported.** Names, employers and occupations are what the filer wrote. fundlens does not
  code industries or correct a filer's mistakes.
- **Federal races only.** No state or local races.
- **Weekly.** Filings and amendments the FEC processes after a weekly build appear in the next one.

## Using the data

The resolved data is published as an open dataset under CC BY 4.0: see the
[dataset page](/dataset). The code that builds it is MIT-licensed and public on
[GitHub](https://github.com/neuroticsasquat-ch/fundlens).

Federal law limits how contributor information may be used (52 U.S.C. 30111(a)(4), 11 CFR 104.15):
information copied from reports filed with the FEC may not be sold or used by any person for the
purpose of soliciting contributions or for commercial purposes, other than using the name and
address of a political committee to solicit contributions from that committee.
