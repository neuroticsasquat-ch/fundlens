import { Title } from "@mantine/core";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import type { ListedRace } from "./raceColumns";

/** One office's races on a cycle page, a section the URL's hash can name. */
function OfficeRaces<T extends ListedRace>({
  anchor,
  office,
  columns,
  races,
  emptyMessage,
}: {
  anchor: string;
  office: string;
  columns: Column<T>[];
  races: T[];
  emptyMessage?: string;
}) {
  return (
    <section aria-labelledby={anchor}>
      <Title order={2} id={anchor} mb="sm">
        {office}
      </Title>
      <DataTable
        columns={columns}
        rows={races}
        rowKey={(race) => race.race_id}
        rowProps={(race) => (race.candidate_count === 0 ? { c: "dimmed" } : {})}
        emptyMessage={emptyMessage}
      />
    </section>
  );
}

export default OfficeRaces;
