# Methodology

fundlens is built from the Federal Election Commission's public bulk data. This page says what goes
in, how money is counted, how individual donors are resolved, and how well that resolution scores
against an independent reference. It is about federal money, except the section on Massachusetts,
the first state fundlens covers from its own regulator's files.

## Data sources and cycles

Every federal figure comes from the FEC's bulk data files for each two-year cycle: committees, candidates,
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

A payee paid by federal committees and by a state's is one payee, on one page. Its total is split by
jurisdiction, and each jurisdiction's committees are ranked in a list of their own. Where federal
committees paid it, their payments alone decide whether it has a page and the name it goes by.

People are found through search instead, not on a page of their own. Searching a name lists, under
"Paid by committees", the names with no page that match it, and under each the committees that
paid it in each cycle, with the amount, the number of payments, and the city and state the
committee reported. One name there can be two people, and one person written two ways is two
names: the reader judges which rows are one person. That list is not indexed by search engines.

## Massachusetts

fundlens is adding states one at a time, starting with Massachusetts. The site's navigation links to
its pages once its first cycle is published. State and federal money are never added together on a
race, candidate, committee or cycle page.

### Sources

Every figure comes from the Massachusetts Office of Campaign and Political Finance (OCPF): its
yearly files of every report and every item on them, its list of filers, and the lists its website
publishes of who was on the ballot and of special elections. A cycle is the same two years as a
federal one, and an odd-year election is in the even cycle that holds it: November 2025 is in 2026.

### What is counted

Many Massachusetts committees report through their bank, and file the same money up to three ways:
a deposit report names the givers, a bank report lists every credit and debit, and a year-end report
gives totals. Other committees itemize on periodic reports. fundlens counts each dollar from one of
them. A late contribution report repeats gifts another report has, and a sub-item itemizes a payment
already counted, so neither is counted again.

- **Individuals' gifts** are the ones a report itemizes, less the refunds of card gifts a deposit
  report lists. A refund on any other report is the committee's spending. Money in the candidate's
  own name, loans the campaign received included, is self-funding, as it is federally. Bills a
  candidate paid out of pocket and reported as a loan are not counted.
- **Committees' gifts** name the giver by its OCPF number. One without a number counts as a
  committee's when its name is one committee's alone, and otherwise as an organization's.
- **Unitemized money** is a lump that names no giver. It is in a committee's reported totals and in
  no itemized figure.
- **Reported totals** are the committee's own reports added up, leaving out the ones that repeat
  another. A few overlaps that only a report's free text reveals are left as filed.

### Spending

A committee that reports through its bank has every debit of its account listed by the bank, and its
spending here is those debits. Any other committee's is the payments on its periodic reports. A card
bill counts once, as the bill: the charges that itemize it are not here. The spending includes loans
repaid and gifts to other committees, which the FEC reports apart from operating expenditures.

Two kinds of payment are listed on the committee's page and not counted:

- **Its own money moved** into savings, a money market account or a certificate of deposit, or to a
  new bank account. The committee's reported spending includes it, so the total here can be less.
- **An independent expenditure**, which is spending for or against a candidate or a ballot measure,
  made apart from any campaign. Among a bank's debits it is found by its wording, or by an amount and
  date that match the committee's own report of one. A committee formed to make them reports them as
  such, and those are not listed here yet: its spending here is only what it cost to run.

What a payment was for is sorted into the same categories as federal spending, with rules added for
the wording Massachusetts filers use. A payee's name is often the bank's line for the payment. The
bank's own words around it (`POS PURCHASE`, `SQ *`) do not set two payments to one firm apart, but a
city, a payment's number or a cut-off word left in the name does, so one firm can be several payees. A line that names
nobody, such as a withdrawal or a service fee, is in the committee's total and in no payee's.

A bank line seldom says whether it paid a person. A payee counts as one when the report gives a first
name, or when the name has no business's word in it and reads like the contributors' names. Some
people are missed, and so have a page.

### Races and ballot flags

The seats the state itself elects come from a calendar, as federal ones do: the six statewide offices
every fourth year, and the Governor's Council, the Senate and the House every cycle, with any special
elections. Nobody publishes a calendar of every city's and county's elections, so any other race,
such as a mayor's, a city council's or a sheriff's, is here only where OCPF marks at least one filer
as on the ballot for it. A campaign account goes on filing between elections, and without that mark
an account alone would invent an election.

A race's candidates are everyone whose latest filing in the cycle names that office and district. A
special election's are the ones OCPF lists for it. An account's money cannot be split between the two,
so someone who ran in both the special and the regular race, by the state's official results, is in
the regular one alone.

Where OCPF marks who was on the ballot, the race page says which candidates were. A race where it
marks nobody shows no such column: whether they were on the ballot is unknown there, not false. That
is every Senate and House race, since OCPF gives no mark for legislators. The marks begin in 2012 for county offices and 2017 for city councils, and cover
most mayors only from 2021.

### Ballot measures

A ballot measure is a question put to the state's voters. Each has a page with the money for it
beside the money against it. OCPF lists the committees on each side of each measure, and that list is
how fundlens knows a committee's side: nothing is inferred from its name. Anyone else who spends on a
measure files a report that says which one and which side. A town's or a region's own question is not
in the list, and has no page.

Each side has three figures for the cycle's two years. Money from any other year is left out, and no
figure is part of another:

- **Raised** is the receipts its committees' own reports give. What one of them gave another on the
  same side is in both committees' receipts, so it is in the side's figure twice.
- **In kind** is the goods and services given to those committees, such as staff time. No receipts
  include them, and they can be the larger figure.
- **Spent by others** is what anyone but those committees reported spending for or against the
  measure.

A committee can be on more than one measure, and its receipts do not say which one they are for. Its
own page lists its measures, and each measure's page marks it as shared and counts all of its money,
what it was given in kind included, even where OCPF ties some of that to one measure. So measures are never added together, and a shared committee's money was not necessarily spent on the
measure whose page it is on.

A side's top donors are the people, organizations and committees that gave its committees most, in
money and in kind together, up to 100 of them. A person whose gifts could not be matched to a donor is there under the
name reported. One reported in two ways is there twice, and may be there as a donor too.

### Donors

A Massachusetts gift is given to a donor the way a new federal one is: the same model compares its
giver's name, ZIP code, city, employer and occupation with every donor fundlens knows, and it joins
the closest that is close enough, or starts a donor of its own. So one person's federal and state
giving is on one page, which gives the total and how it splits. A donor who gives federally keeps
the name, employer and address their federal gifts report; a Massachusetts gift only fills in one
that no federal gift gives.

A giver is joined only to a donor that looks like one person. The donor's records, with the giver's,
must hold no more than one middle initial, and a giver spelled in a way not seen before must share a
first name, last name and ZIP code with one of them. Where that fails, the giver's Massachusetts gifts
have no donor: they are in no donor's page or total, and in no list of top donors but a ballot
measure's. They still count in a
candidate's gift sizes, where each spelling of such a giver counts as one donor. So a person spelled
two ways is counted twice, and may be under a smaller gift size than all they gave.

No FEC id ties a state gift to a person, so before any join was published a sample of 2024's was
labelled by language models. No person checked the labels. The result is under "How well it scores".

### What is not covered

- **Candidates who file with a city or town clerk** instead of OCPF. City councilors file with OCPF
  only in the largest cities.
- **Money not loaded yet.** The note on each Massachusetts page says which kinds of money are loaded
  and which are not. One that is not is left out of the page, never shown as zero.
- **Election results and lobbying.**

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
- **One state.** State and local races are Massachusetts' alone, as far as its section above says. No
  other state's are covered.
- **Weekly.** Filings and amendments the FEC processes after a weekly build appear in the next one.

## Using the data

The resolved data is published as an open dataset under CC BY 4.0: see the
[dataset page](/dataset). The code that builds it is MIT-licensed and public on
[GitHub](https://github.com/neuroticsasquat-ch/fundlens).

Federal law limits how contributor information may be used (52 U.S.C. 30111(a)(4), 11 CFR 104.15):
information copied from reports filed with the FEC may not be sold or used by any person for the
purpose of soliciting contributions or for commercial purposes, other than using the name and
address of a political committee to solicit contributions from that committee.
