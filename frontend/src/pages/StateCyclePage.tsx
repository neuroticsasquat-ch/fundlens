import { Anchor, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { BallotMeasureSummary, State, StateOfficeRaces, StateRaceSummary } from "../api/client";
import { columnsWithFigures } from "../components/columns";
import { CycleCoverageNote } from "../components/CoverageNote";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import { count, money, moneyCompact, reportedMoney } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { measureName, measurePath, SIDES } from "../domain/ballotMeasures";
import { statePath } from "../domain/jurisdictions";
import { stateOfficeLabel, stateOfficeSegment, stateRaceLabel } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { useScrollToHash } from "./entityCycle";
import NotFound from "./NotFound";
import OfficeRaces from "./OfficeRaces";
import { raceColumns } from "./raceColumns";
import StateRoute from "./StateRoute";

const COLUMNS = raceColumns<StateRaceSummary>((race) => stateRaceLabel(race.slug));

/** `/ma/:cycle`: a state's cycle, its ballot measures and then every race, the local ones last. */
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
  // Once both have answered: the summary's note and measures go in above the races.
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
            {!!summary.data?.ballot_measures.length && (
              <Measures state={state.code} measures={summary.data.ballot_measures} />
            )}
            <Offices offices={offices} />
          </>
        )}
      </QueryStatus>
    </Stack>
  );
}

/** Each measure's money, a pair of columns to a side: neither figure says much without the other. */
const measureColumns = (state: string): Column<BallotMeasureSummary>[] => [
  {
    key: "measure",
    header: "Measure",
    render: (measure) => (
      <Anchor component={Link} to={measurePath(state, measure.cycle, measure.number)}>
        {measureName(measure)}
      </Anchor>
    ),
  },
  ...SIDES.flatMap(({ side, word }): Column<BallotMeasureSummary>[] => [
    {
      key: `raised-${side}`,
      header: `Raised ${word}`,
      align: "right",
      render: (measure) => reportedMoney(measure[side].raised),
      sortValue: (measure) => measure[side].raised,
    },
    {
      key: `in-kind-${side}`,
      header: `In kind ${word}`,
      align: "right",
      render: (measure) => money(measure[side].in_kind),
      sortValue: (measure) => measure[side].in_kind,
    },
  ]),
];

function Measures({ state, measures }: { state: string; measures: BallotMeasureSummary[] }) {
  const columns = columnsWithFigures(measureColumns(state), measures);
  return (
    <section aria-labelledby="ballot-measures">
      <Title order={2} id="ballot-measures" mb="sm">
        Ballot measures
      </Title>
      <DataTable columns={columns} rows={measures} rowKey={(measure) => measure.measure_id} />
      <Text c="dimmed" size="sm" mt="sm">
        Raised: the receipts of the committees on that side. In kind: goods and services given to
        them, which their receipts leave out. A committee on more than one measure is counted whole
        on each, so measures do not add up.
      </Text>
    </section>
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
