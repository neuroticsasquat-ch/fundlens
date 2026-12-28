import { Anchor, Select, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { Office, RaceSummary } from "../api/client";
import QueryStatus from "../components/QueryStatus";
import { count, moneyCompact } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { officeLabel, raceLabel, stateName } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { useScrollToHash } from "./entityCycle";
import NotFound from "./NotFound";
import OfficeRaces from "./OfficeRaces";
import { raceColumns } from "./raceColumns";

const SECTIONS: { office: Office; anchor: string }[] = [
  { office: "P", anchor: "president" },
  { office: "S", anchor: "senate" },
  { office: "H", anchor: "house" },
];

const COLUMNS = raceColumns<RaceSummary>(raceLabel);

/** `/cycles/:cycle`: every race in the cycle, by office, then state and district. */
function CyclePage() {
  const cycle = parseCycle(useParams().cycle);
  if (cycle === undefined) return <NotFound />;
  // Keyed, so the state filter starts over in another cycle.
  return <CycleIndex key={cycle} cycle={cycle} />;
}

function CycleIndex({ cycle }: { cycle: number }) {
  usePageTitle(`${cycle} races`);
  const races = $api.useQuery("get", "/v1/cycles/{cycle}/races", {
    params: { path: { cycle } },
  });
  const summary = $api.useQuery("get", "/v1/cycles").data?.find((c) => c.cycle === cycle);
  const [state, setState] = useState<string | null>(null);
  useScrollToHash(races.data !== undefined);

  return (
    <Stack gap="lg" py="md">
      <Stack gap={4}>
        <Title order={1}>{cycle} races</Title>
        {summary && (
          <Text c="dimmed">
            {count(summary.race_count)} races · {moneyCompact(summary.total_amount)} raised
          </Text>
        )}
      </Stack>
      <QueryStatus
        query={races}
        notFound={
          <Stack>
            <Text>No {cycle} cycle.</Text>
            <Anchor component={Link} to="/">
              Back to fundlens
            </Anchor>
          </Stack>
        }
      >
        {(rows) => {
          const states = [...new Set(rows.map((r) => r.state).filter((s) => s !== "US"))]
            .map((code) => ({ value: code, label: stateName(code) }))
            .sort((a, b) => a.label.localeCompare(b.label));
          return (
            <Stack gap="lg">
              <Select
                aria-label="State"
                w={240}
                data={[{ value: "", label: "All states" }, ...states]}
                value={state ?? ""}
                allowDeselect={false}
                onChange={(value) => setState(value || null)}
              />
              {SECTIONS.map(({ office, anchor }) => {
                const inOffice = rows.filter((r) => r.office === office);
                if (inOffice.length === 0) return null;
                // President is the whole country's race, never one state's.
                const shown =
                  state === null || office === "P"
                    ? inOffice
                    : inOffice.filter((r) => r.state === state);
                return (
                  <OfficeRaces
                    key={office}
                    anchor={anchor}
                    office={officeLabel(office)}
                    columns={COLUMNS}
                    races={shown}
                    emptyMessage={`No ${officeLabel(office)} races in ${stateName(state ?? "")}.`}
                  />
                );
              })}
            </Stack>
          );
        }}
      </QueryStatus>
    </Stack>
  );
}

export default CyclePage;
