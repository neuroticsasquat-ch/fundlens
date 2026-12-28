import { Anchor } from "@mantine/core";
import { Link } from "react-router";
import type { RaceSummary } from "../api/client";
import type { Column } from "../components/DataTable";
import { count, money } from "../components/format";
import { raceRoute } from "../search/target";

/** What a cycle page lists of a race, federal or a state's: their offices alone differ. */
export type ListedRace = Omit<RaceSummary, "office">;

const total = (race: ListedRace) =>
  race.total_individual + (race.total_committee ?? 0) + (race.total_jfc_transfers ?? 0);

/** A cycle page's columns: each race, named by `label` and linked to its page, and its money. */
export function raceColumns<T extends ListedRace>(label: (race: T) => string): Column<T>[] {
  return [
    {
      key: "race",
      header: "Race",
      render: (race) => (
        // Dimmed with its row: nobody is running in it.
        <Anchor
          component={Link}
          to={raceRoute(race.slug)}
          c={race.candidate_count === 0 ? "dimmed" : undefined}
        >
          {label(race)}
        </Anchor>
      ),
    },
    {
      key: "candidates",
      header: "Candidates",
      align: "right",
      render: (race) => count(race.candidate_count),
    },
    {
      key: "individual",
      header: "From individuals",
      align: "right",
      render: (race) => money(race.total_individual),
      sortValue: (race) => race.total_individual,
    },
    {
      key: "committee",
      header: "From committees",
      align: "right",
      render: (race) => money(race.total_committee),
      sortValue: (race) => race.total_committee,
    },
    {
      key: "jfc",
      header: "Via joint fundraising",
      align: "right",
      render: (race) => money(race.total_jfc_transfers),
      sortValue: (race) => race.total_jfc_transfers,
    },
    {
      key: "total",
      header: "Total",
      align: "right",
      render: (race) => money(total(race)),
      sortValue: total,
    },
  ];
}
