import { Anchor, Badge, Group, Stack, Text, Title } from "@mantine/core";
import { useMemo } from "react";
import { Link, Navigate, useParams, useSearchParams } from "react-router";
import { $api } from "../api/client";
import { isProblem } from "../api/query";
import type { Office, Race, RaceCandidate, RaceTopCommittee, RaceTopDonor } from "../api/client";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import TopDonorsTable from "../components/TopDonorsTable";
import { availableMoney, count, DASH, money, reportedMoney } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { candidateName, candidateTotal } from "../domain/candidates";
import { officeLabel, raceLabel } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { partyColour } from "../theme";
import CandidateTotalsChart from "./CandidateTotalsChart";
import NotFound from "./NotFound";
import { outsideSpendingSummary } from "./outsideSpendingSummary";
import RaceOutsideSpending from "./RaceOutsideSpending";

/** The URL's office segment, as the API takes it, and its FEC office code. */
const OFFICES = { president: "P", senate: "S", house: "H" } as const satisfies Record<
  string,
  Office
>;

type OfficeSegment = keyof typeof OFFICES;

const isOfficeSegment = (office: string | undefined): office is OfficeSegment =>
  office !== undefined && Object.hasOwn(OFFICES, office);

// The API's pattern for a race's place: `MD`, `MD-05`, `US`. Anything else is no race at all.
const PLACE = /^[A-Z]{2}(-[0-9]{2})?$/;

// FEC's incumbent/challenger/open code (`CAND_ICI`).
const SEAT_STATUS: Record<string, string> = { I: "Incumbent", C: "Challenger", O: "Open" };

const CANDIDATE_COLUMNS: Column<RaceCandidate>[] = [
  {
    key: "name",
    header: "Candidate",
    render: (candidate) => (
      <Anchor component={Link} to={`/candidate/${candidate.candidate_id}`}>
        {candidateName(candidate)}
      </Anchor>
    ),
    sortValue: candidateName,
  },
  {
    key: "party",
    header: "Party",
    render: (candidate) =>
      candidate.party ? (
        <Badge variant="light" color={partyColour(candidate.party)}>
          {candidate.party}
        </Badge>
      ) : (
        DASH
      ),
  },
  {
    key: "status",
    header: "Status",
    render: (candidate) =>
      SEAT_STATUS[candidate.incumbent_challenger_open ?? ""] ??
      candidate.incumbent_challenger_open ??
      DASH,
  },
  {
    key: "individual",
    header: "From individuals",
    align: "right",
    render: (candidate) => money(candidate.total_individual),
    sortValue: (candidate) => candidate.total_individual,
  },
  {
    key: "committee",
    header: "From committees",
    align: "right",
    render: (candidate) => money(candidate.total_committee),
    sortValue: (candidate) => candidate.total_committee,
  },
  {
    key: "jfc",
    header: "Via joint fundraising",
    align: "right",
    render: (candidate) => money(candidate.total_jfc_transfers),
    sortValue: (candidate) => candidate.total_jfc_transfers,
  },
  {
    key: "self",
    header: "Self-funding",
    align: "right",
    render: (candidate) => money(candidate.self_funding),
    sortValue: (candidate) => candidate.self_funding,
  },
  {
    key: "total",
    header: "Total",
    align: "right",
    render: (candidate) => money(candidateTotal(candidate)),
    sortValue: candidateTotal,
  },
  // What the candidate's committees paid out to run their campaign: never taken off what they
  // raised, so beside their Total and in no sum of it. No counted payment is "not available".
  {
    key: "spending",
    header: "Spending",
    align: "right",
    render: (candidate) => availableMoney(candidate.total_operating_expenditures),
    sortValue: (candidate) => candidate.total_operating_expenditures,
  },
  // FEC's reported figure, not fundlens's itemized money, so last and never in a total.
  {
    key: "cash-on-hand",
    header: "Cash on hand",
    align: "right",
    render: (candidate) => reportedMoney(candidate.reported?.cash_on_hand_end),
    sortValue: (candidate) => candidate.reported?.cash_on_hand_end ?? null,
  },
];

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

/** "2024 Senate · Maryland", "2024 House · Maryland 5th", "2024 President". */
function raceHeading(race: Pick<Race, "cycle" | "office" | "state" | "district">): string {
  const office = `${race.cycle} ${officeLabel(race.office)}`;
  // The special badge says "special"; the heading names the seat.
  return race.office === "P" ? office : `${office} · ${raceLabel({ ...race, is_special: false })}`;
}

/** `/race/:cycle/:office/:place` (`?special=1` for the special race): one race and its money. */
function RacePage() {
  const params = useParams();
  const [search] = useSearchParams();
  const cycle = parseCycle(params.cycle);
  const { office, place } = params;
  if (cycle === undefined || !isOfficeSegment(office) || !place || !PLACE.test(place)) {
    return <NotFound />;
  }
  const special = search.get("special") === "1";
  // Keyed, so a table's sort starts over in another race.
  return (
    <RaceView
      key={`${cycle}/${office}/${place}/${special}`}
      cycle={cycle}
      office={office}
      place={place}
      special={special}
    />
  );
}

function RaceView({
  cycle,
  office,
  place,
  special,
}: {
  cycle: number;
  office: OfficeSegment;
  place: string;
  special: boolean;
}) {
  const race = $api.useQuery("get", "/v1/races/{cycle}/{office}/{place}", {
    params: { path: { cycle, office, place }, query: special ? { special: true } : undefined },
  });
  // A seat whose only race in the cycle is a special (1994 Oklahoma, 2018 Alabama) has no regular
  // race, yet the cycle switcher and a seat's other links name the regular one: when it is a 404,
  // look for the special and go there instead.
  const noRegular =
    !special && race.isError && isProblem(race.error) && race.error.status === 404;
  const specialRace = $api.useQuery(
    "get",
    "/v1/races/{cycle}/{office}/{place}",
    { params: { path: { cycle, office, place }, query: { special: true } } },
    { enabled: noRegular },
  );
  const label = officeLabel(OFFICES[office]);
  usePageTitle(race.data ? raceHeading(race.data) : `${cycle} ${label} race`);

  if (noRegular && !specialRace.isError) {
    return (
      <QueryStatus query={specialRace}>
        {() => <Navigate replace to={{ search: "?special=1" }} />}
      </QueryStatus>
    );
  }

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={race}
        notFound={
          <Stack>
            <Title order={1}>
              No {label} {special ? "special " : ""}race for {place} in {cycle}
            </Title>
            <Anchor component={Link} to={`/cycles/${cycle}`}>
              All {cycle} races
            </Anchor>
          </Stack>
        }
      >
        {(data) => <RaceDetail race={data} />}
      </QueryStatus>
    </Stack>
  );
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

function RaceDetail({ race }: { race: Race }) {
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
          <Title order={1}>{raceHeading(race)}</Title>
          {race.is_special && <Badge size="lg">Special</Badge>}
        </Group>
        <Text c="dimmed">
          {count(race.candidate_count)}{" "}
          {race.candidate_count === 1 ? "candidate" : "candidates"} ·{" "}
          {money(race.total_individual)} from individuals · {money(race.total_committee)} from
          committees
          {(race.total_jfc_transfers ?? 0) > 0 &&
            ` · ${money(race.total_jfc_transfers)} via joint fundraising`}
        </Text>
        {outside && <Text c="dimmed">{outside}</Text>}
      </Stack>
      {race.candidates.length === 0 ? (
        <Text>
          This race has no candidates.{" "}
          <Anchor component={Link} to={`/cycles/${race.cycle}`}>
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
                columns={CANDIDATE_COLUMNS}
                rows={race.candidates}
                rowKey={(candidate) => candidate.candidate_id}
                defaultSort={{ key: "total", direction: "desc" }}
              />
              <Text c="dimmed" size="sm">
                Spending: the operating expenditures the candidate&apos;s committees itemized,
                never taken off what they raised. Each committee&apos;s page lists the payments.
              </Text>
              <Text c="dimmed" size="sm">
                Cash on hand: what each campaign reported to the FEC it held at the end of its
                latest report, never added to what it raised.
              </Text>
            </Stack>
          </section>
          <RaceOutsideSpending race={race} />
          <section aria-labelledby="top-committees">
            <Title order={2} id="top-committees" mb="sm">
              Top contributing committees
            </Title>
            <DataTable
              columns={COMMITTEE_COLUMNS}
              rows={committees}
              rowKey={(committee) => committee.committee_id}
              emptyMessage="No committee has given to a candidate in this race."
            />
          </section>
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
        </>
      )}
    </Stack>
  );
}

export default RacePage;
