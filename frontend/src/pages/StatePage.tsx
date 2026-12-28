import { Stack, Text, Title } from "@mantine/core";
import { $api } from "../api/client";
import type { State } from "../api/client";
import CoverageNote from "../components/CoverageNote";
import QueryStatus from "../components/QueryStatus";
import { usePageTitle } from "../components/usePageTitle";
import { regulator, statePath } from "../domain/jurisdictions";
import { stateOfficeLabel, stateOfficeSegment } from "../domain/states";
import CycleGlance from "./CycleGlance";
import StateRoute from "./StateRoute";

/** `/ma`: a state's front door, its newest cycle at a glance and what fundlens holds of it. */
function StatePage() {
  return <StateRoute>{(state) => <StateHome key={state.code} state={state} />}</StateRoute>;
}

function StateHome({ state }: { state: State }) {
  usePageTitle(state.name);
  const [newest, ...earlier] = state.cycles;

  return (
    <Stack gap="xl" py="md">
      <Stack gap="xs">
        <Title order={1}>Who funds {state.name} races.</Title>
        <Text c="dimmed" maw={720}>
          Candidate and committee money for {state.name}&apos;s own offices, as reported to{" "}
          {regulator(state.code).name}. Its races for Congress are among the federal ones.
        </Text>
      </Stack>
      {newest === undefined ? (
        <Text>No cycles are published yet.</Text>
      ) : (
        <NewestCycle state={state} cycle={newest} earlier={earlier} />
      )}
    </Stack>
  );
}

function NewestCycle({
  state,
  cycle,
  earlier,
}: {
  state: State;
  cycle: number;
  earlier: number[];
}) {
  const path = { params: { path: { state: state.code, cycle } } };
  const summary = $api.useQuery("get", "/v1/states/{state}/cycles/{cycle}", path);
  const races = $api.useQuery("get", "/v1/states/{state}/cycles/{cycle}/races", path);
  // A state's offices are its own, and a local one is there only in a cycle that elects it.
  const offices = (races.data ?? []).map(({ office, races: [first] }) => ({
    anchor: stateOfficeSegment(first.slug),
    name: stateOfficeLabel(office),
  }));

  return (
    <QueryStatus query={summary}>
      {(current) => (
        <CycleGlance
          current={current}
          earlier={earlier}
          asOf={current.source_date}
          path={(each) => statePath(state.code, each)}
          offices={offices}
        >
          <CoverageNote state={state.code} coverage={current} />
          {races.isError && <QueryStatus query={races}>{() => null}</QueryStatus>}
        </CycleGlance>
      )}
    </QueryStatus>
  );
}

export default StatePage;
