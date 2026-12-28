import { Anchor, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { State, StateOfficeRaces, StateRaceSummary } from "../api/client";
import { columnsWithFigures } from "../components/columns";
import { CycleCoverageNote } from "../components/CoverageNote";
import QueryStatus from "../components/QueryStatus";
import { count, moneyCompact } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { statePath } from "../domain/jurisdictions";
import { stateOfficeLabel, stateOfficeSegment, stateRaceLabel } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { useScrollToHash } from "./entityCycle";
import NotFound from "./NotFound";
import OfficeRaces from "./OfficeRaces";
import { raceColumns } from "./raceColumns";
import StateRoute from "./StateRoute";

const COLUMNS = raceColumns<StateRaceSummary>((race) => stateRaceLabel(race.slug));

/** `/ma/:cycle`: every race of a state's cycle, by office, the local ones last. */
function StateCyclePage() {
  const cycle = parseCycle(useParams().cycle);
  if (cycle === undefined) return <NotFound />;
  return (
    <StateRoute>
      {(state) => <StateCycleIndex key={`${state.code}/${cycle}`} state={state} cycle={cycle} />}
    </StateRoute>
  );
}

function StateCycleIndex({ state, cycle }: { state: State; cycle: number }) {
  const title = `${cycle} ${state.name} races`;
  usePageTitle(title);
  const path = { params: { path: { state: state.code, cycle } } };
  const summary = $api.useQuery("get", "/v1/states/{state}/cycles/{cycle}", path);
  const races = $api.useQuery("get", "/v1/states/{state}/cycles/{cycle}/races", path);
  // Once both have answered: the summary's note goes in above the races.
  useScrollToHash(races.data !== undefined && !summary.isPending);

  return (
    <Stack gap="lg" py="md">
      <Stack gap={4}>
        <Title order={1}>{title}</Title>
        {summary.data && (
          <Text c="dimmed">
            {count(summary.data.race_count)} races · {moneyCompact(summary.data.total_amount)} raised
          </Text>
        )}
      </Stack>
      <QueryStatus
        query={races}
        notFound={
          <Stack>
            <Text>
              No {cycle} cycle of {state.name}.
            </Text>
            <Anchor component={Link} to={statePath(state.code)}>
              {state.name}
            </Anchor>
          </Stack>
        }
      >
        {(offices) => (
          <>
            <CycleCoverageNote jurisdiction={state.code} cycle={cycle} />
            <Offices offices={offices} />
          </>
        )}
      </QueryStatus>
    </Stack>
  );
}

function Offices({ offices }: { offices: StateOfficeRaces[] }) {
  // Over the whole cycle, so that every office's table has the same columns.
  const columns = columnsWithFigures(
    COLUMNS,
    offices.flatMap(({ races }) => races),
  );
  return offices.map(({ office, races }) => (
    <OfficeRaces
      key={office}
      anchor={stateOfficeSegment(races[0].slug)}
      office={stateOfficeLabel(office)}
      columns={columns}
      races={races}
    />
  ));
}

export default StateCyclePage;
