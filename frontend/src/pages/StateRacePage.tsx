import { Anchor, Badge, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { State, StateRace, StateRaceCandidate } from "../api/client";
import { columnsWithFigures } from "../components/columns";
import { CycleCoverageNote } from "../components/CoverageNote";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import { DASH } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { regulator, statePath } from "../domain/jurisdictions";
import { stateOfficeLabel, stateRaceLabel } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { CANDIDATE_COLUMNS } from "./candidateColumns";
import NotFound from "./NotFound";
import RaceDetail from "./RaceDetail";
import StateRoute from "./StateRoute";

// The API's patterns for the two segments. Anything else is no race at all.
const OFFICE = /^[a-z-]+$/;
const PLACE = /^[a-z0-9-]+$/;

const BALLOT_COLUMN: Column<StateRaceCandidate> = {
  key: "ballot",
  header: "Ballot",
  render: ({ on_ballot: onBallot }) => {
    if (onBallot === null) return DASH;
    return onBallot ? (
      <Badge variant="light" color="green">
        On the ballot
      </Badge>
    ) : (
      <Text size="sm" c="dimmed">
        Not on the ballot
      </Text>
    );
  },
};

/**
 * A state race's columns: the federal ones it has data for. The ballot mark is there only where
 * the state gives one (ADR-0016: none is unknown, not false), the party only in a partisan race,
 * and never the FEC's incumbent or challenger status, which no state's files have.
 */
function candidateColumns(candidates: StateRaceCandidate[]): Column<StateRaceCandidate>[] {
  const flagged = candidates.some((candidate) => candidate.on_ballot !== null);
  const partisan = candidates.some((candidate) => candidate.party !== null);
  const [name, ...others] = columnsWithFigures<StateRaceCandidate>(
    CANDIDATE_COLUMNS,
    candidates,
  ).filter(({ key }) => key !== "status" && (key !== "party" || partisan));
  return [name, ...(flagged ? [BALLOT_COLUMN] : []), ...others];
}

/** "2024 Massachusetts House · 3rd Suffolk", "2022 Massachusetts Governor". */
function raceHeading({ cycle, office, slug }: StateRace, state: State): string {
  // The special badge says "special"; the heading names the regular race.
  const place = stateRaceLabel(slug.replace(/-special$/, ""));
  const named = office === "statewide" ? place : `${stateOfficeLabel(office)} · ${place}`;
  return `${cycle} ${state.name} ${named}`;
}

/** `/ma/:cycle/:office/:place`: one of a state's races and its money, built as a federal one's. */
function StateRacePage() {
  const { office = "", place = "", ...params } = useParams();
  const cycle = parseCycle(params.cycle);
  if (cycle === undefined || !OFFICE.test(office) || !PLACE.test(place)) return <NotFound />;
  return (
    <StateRoute>
      {(state) => (
        // Keyed, so a table's sort starts over in another race.
        <StateRaceView
          key={`${state.code}/${cycle}/${office}/${place}`}
          state={state}
          cycle={cycle}
          office={office}
          place={place}
        />
      )}
    </StateRoute>
  );
}

function StateRaceView({
  state,
  cycle,
  office,
  place,
}: {
  state: State;
  cycle: number;
  office: string;
  place: string;
}) {
  const race = $api.useQuery("get", "/v1/states/{state}/races/{cycle}/{office}/{place}", {
    params: { path: { state: state.code, cycle, office, place } },
  });
  usePageTitle(race.data ? raceHeading(race.data, state) : `${cycle} ${state.name} race`);
  const cyclePath = statePath(state.code, cycle);

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={race}
        notFound={
          <Stack>
            <Title order={1}>
              No {state.name} race at {office}/{place} in {cycle}
            </Title>
            <Anchor component={Link} to={cyclePath}>
              All {cycle} {state.name} races
            </Anchor>
          </Stack>
        }
      >
        {(data) => <StateRaceDetail race={data} state={state} cyclePath={cyclePath} />}
      </QueryStatus>
    </Stack>
  );
}

function StateRaceDetail({
  race,
  state,
  cyclePath,
}: {
  race: StateRace;
  state: State;
  cyclePath: string;
}) {
  const columns = candidateColumns(race.candidates);
  return (
    <RaceDetail
      race={race}
      jurisdiction={state.code}
      heading={raceHeading(race, state)}
      columns={columns}
      cyclePath={cyclePath}
      notes={
        columns.includes(BALLOT_COLUMN) && (
          <Text c="dimmed" size="sm">
            Ballot: whether {regulator(state.code).inText} marks the candidate as on the ballot for
            this race in the cycle.
          </Text>
        )
      }
    >
      <CycleCoverageNote jurisdiction={state.code} cycle={race.cycle} />
    </RaceDetail>
  );
}

export default StateRacePage;
