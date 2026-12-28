import { Anchor, Paper, Text } from "@mantine/core";
import { Link } from "react-router";
import { $api } from "../api/client";
import type { CoverageKind, State } from "../api/client";
import { FEDERAL, COVERAGE_LABELS, regulator } from "../domain/jurisdictions";
import QueryStatus from "./QueryStatus";
import { isoDate } from "./format";

/** What a state's coverage says, for one cycle or for every one it has. */
export type Coverage = Pick<State, "loaded" | "not_loaded" | "source_date">;

const list = new Intl.ListFormat("en-US", { type: "conjunction" });
const kinds = (loaded: CoverageKind[]) => list.format(loaded.map((kind) => COVERAGE_LABELS[kind]));

/**
 * Whose figures a state's page shows, and what is and is not loaded (state foundation spec §3.4).
 * What is not loaded is left out of the page, so the note is where a reader learns it exists.
 */
function CoverageNote({ state, coverage }: { state: string; coverage: Coverage }) {
  const { loaded, not_loaded: notLoaded, source_date: sourceDate } = coverage;
  return (
    <Paper component="section" aria-label="What is loaded" withBorder p="md">
      <Text size="sm">
        Figures are from {regulator(state).name}
        {sourceDate && `, downloaded ${isoDate(sourceDate)}`}.
        {loaded.length > 0 && ` Loaded: ${kinds(loaded)}.`}
        {notLoaded.length > 0 &&
          ` Not loaded yet, so left out rather than shown as zero: ${kinds(notLoaded)}.`}{" "}
        <Anchor component={Link} to="/methodology" inherit>
          Methodology
        </Anchor>
      </Text>
    </Paper>
  );
}

/**
 * The coverage note of one cycle of a jurisdiction, for a page whose own data does not carry it.
 * Nothing for a federal page, or until the state's cycle has loaded; an error if it cannot, since
 * the page has left out what the note would name.
 */
export function CycleCoverageNote({
  jurisdiction,
  cycle,
}: {
  jurisdiction: string;
  cycle: number;
}) {
  const query = $api.useQuery(
    "get",
    "/v1/states/{state}/cycles/{cycle}",
    { params: { path: { state: jurisdiction, cycle } } },
    { enabled: jurisdiction !== FEDERAL },
  );
  if (query.isPending) return null;
  return (
    <QueryStatus query={query}>
      {(data) => <CoverageNote state={jurisdiction} coverage={data} />}
    </QueryStatus>
  );
}

export default CoverageNote;
