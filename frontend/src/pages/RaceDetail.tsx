import { Anchor, Badge, Group, Stack, Text, Title } from "@mantine/core";
import { useMemo } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Race, RaceCandidate, RaceTopCommittee, RaceTopDonor } from "../api/client";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import TopDonorsTable from "../components/TopDonorsTable";
import { count, money } from "../components/format";
import { candidateName } from "../domain/candidates";
import { FEDERAL, regulator } from "../domain/jurisdictions";
import CandidateTotalsChart from "./CandidateTotalsChart";
import { outsideSpendingSummary } from "./outsideSpendingSummary";
import RaceOutsideSpending from "./RaceOutsideSpending";

/** What a race page shows, federal or a state's: their offices and candidates' fields differ. */
type RaceMoney<C extends RaceCandidate> = Omit<Race, "office" | "candidates"> & { candidates: C[] };

const COMMITTEE_COLUMNS: Column<RaceTopCommittee>[] = [
  {
    key: "rank",
    header: "Rank",
    align: "right",
    render: (committee) => count(committee.rank),
    sortValue: (committee) => committee.rank,
  },
  {
    key: "name",
    header: "Committee",
    render: (committee) => (
      <Anchor component={Link} to={`/committee/${committee.committee_id}`}>
        {committee.name ?? committee.committee_id}
      </Anchor>
    ),
  },
  {
    key: "amount",
    header: "Amount",
    align: "right",
    render: (committee) => money(committee.amount),
    sortValue: (committee) => committee.amount,
  },
];

/**
 * The "Given to" column of a race's top donors: what each donor gave each candidate, most first,
 * the candidate linked to their page.
 */
function givenToColumn(candidates: RaceCandidate[]): Column<RaceTopDonor> {
  const names = new Map(candidates.map((candidate) => [candidate.candidate_id, candidate]));
  return {
    key: "given-to",
    header: "Given to",
    render: (donor) => (
      <Stack gap={0}>
        {[...donor.candidates]
          .sort((a, b) => b.amount - a.amount)
          .map(({ candidate_id, amount }) => {
            const candidate = names.get(candidate_id);
            return (
              <Text key={candidate_id} size="sm">
                <Anchor component={Link} to={`/candidate/${candidate_id}`} inherit>
                  {candidate ? candidateName(candidate) : candidate_id}
                </Anchor>{" "}
                {money(amount)}
              </Text>
            );
          })}
      </Stack>
    ),
  };
}

/**
 * The committees that gave most to the race's candidates, ranked among themselves. Gold's list
 * ranks their independent expenditures with them (spec §7.1), but the race's top outside
 * spenders list those by candidate and side, which a committee's for and against summed would
 * hide (every-FEC-dollar spec §6.5: the page decides which list it shows).
 */
const contributingCommittees = (committees: RaceTopCommittee[]): RaceTopCommittee[] =>
  committees
    .filter((committee) => committee.kind === "contribution")
    .map((committee, index) => ({ ...committee, rank: index + 1 }));

/**
 * One race and its money, federal or a state's, under `heading`. `columns` are its candidates'
 * table's, `notes` go under that table, and `cyclePath` is the page of its cycle's races;
 * `children` go under the heading. A list a state has no data for is left out, where a federal
 * race's says that it is empty.
 */
function RaceDetail<C extends RaceCandidate>({
  race,
  jurisdiction,
  heading,
  columns,
  cyclePath,
  notes,
  children,
}: {
  race: RaceMoney<C>;
  jurisdiction: string;
  heading: string;
  columns: Column<C>[];
  cyclePath: string;
  notes?: ReactNode;
  children?: ReactNode;
}) {
  const federal = jurisdiction === FEDERAL;
  const has = (key: string) => columns.some((column) => column.key === key);
  const donorColumns = useMemo(() => [givenToColumn(race.candidates)], [race.candidates]);
  const committees = useMemo(
    () => contributingCommittees(race.top_committees),
    [race.top_committees],
  );
  const outside = outsideSpendingSummary(race.outside_spending);
  return (
    <Stack gap="xl">
      <Stack gap={4}>
        <Group gap="sm">
          <Title order={1}>{heading}</Title>
          {race.is_special && <Badge size="lg">Special</Badge>}
        </Group>
        <Text c="dimmed">
          {count(race.candidate_count)}{" "}
          {race.candidate_count === 1 ? "candidate" : "candidates"} ·{" "}
          {money(race.total_individual)} from individuals
          {race.total_committee !== null && ` · ${money(race.total_committee)} from committees`}
          {(race.total_jfc_transfers ?? 0) > 0 &&
            ` · ${money(race.total_jfc_transfers)} via joint fundraising`}
        </Text>
        {outside && <Text c="dimmed">{outside}</Text>}
      </Stack>
      {children}
      {race.candidates.length === 0 ? (
        <Text>
          This race has no candidates.{" "}
          <Anchor component={Link} to={cyclePath}>
            All {race.cycle} races
          </Anchor>
        </Text>
      ) : (
        <>
          <section aria-labelledby="candidates">
            <Title order={2} id="candidates" mb="sm">
              Candidates
            </Title>
            <Stack gap="md">
              <CandidateTotalsChart candidates={race.candidates} />
              <DataTable
                columns={columns}
                rows={race.candidates}
                rowKey={(candidate) => candidate.candidate_id}
                defaultSort={{ key: "total", direction: "desc" }}
              />
              {notes}
              {has("spending") && (
                <Text c="dimmed" size="sm">
                  Spending: the operating expenditures the candidate&apos;s committees itemized,
                  never taken off what they raised. Each committee&apos;s page lists the payments.
                </Text>
              )}
              {has("cash-on-hand") && (
                <Text c="dimmed" size="sm">
                  Cash on hand: what each campaign reported to {regulator(jurisdiction).inText} it
                  held at the end of its latest report, never added to what it raised.
                </Text>
              )}
            </Stack>
          </section>
          <RaceOutsideSpending race={race} />
          {race.total_committee !== null && (
            <section aria-labelledby="top-committees">
              <Title order={2} id="top-committees" mb="sm">
                Top contributing committees
              </Title>
              <DataTable
                columns={COMMITTEE_COLUMNS}
                rows={committees}
                rowKey={(committee) => committee.committee_id}
                // A state's race can have money from committees that no page here is about.
                emptyMessage={
                  race.total_committee > 0
                    ? "fundlens has no page for the committees that gave in this race."
                    : "No committee has given to a candidate in this race."
                }
              />
            </section>
          )}
          {(federal || race.top_donors.length > 0) && (
            <section aria-labelledby="top-donors">
              <Title order={2} id="top-donors" mb="sm">
                Top donors
              </Title>
              <TopDonorsTable
                rows={race.top_donors}
                extraColumns={donorColumns}
                emptyMessage="No resolved individual donor has given to a candidate in this race."
              />
            </section>
          )}
        </>
      )}
    </Stack>
  );
}

export default RaceDetail;
