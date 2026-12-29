import { Anchor, Title } from "@mantine/core";
import { Link } from "react-router";
import type { TopDonor } from "../api/client";
import { useDonorsLoaded } from "../api/states";
import { donorName } from "../domain/donors";
import DataTable from "./DataTable";
import type { Column } from "./DataTable";
import { count, money } from "./format";

const rankColumn: Column<TopDonor> = {
  key: "rank",
  header: "Rank",
  align: "right",
  render: (donor) => count(donor.rank),
  sortValue: (donor) => donor.rank,
};

const donorColumn: Column<TopDonor> = {
  key: "donor",
  header: "Donor",
  render: (donor) => (
    <Anchor component={Link} to={`/donor/${donor.donor_id}`}>
      {donorName(donor)}
    </Anchor>
  ),
};

const amountColumn: Column<TopDonor> = {
  key: "amount",
  header: "Amount",
  align: "right",
  render: (donor) => money(donor.amount),
  sortValue: (donor) => donor.amount,
};

/**
 * A page's "Top donors" section (spec §7.1) for one cycle: most first, each donor linked to their
 * page. A state's has none until its coverage of the cycle says its donors are loaded, since an
 * empty list would say that nobody gave (state foundation spec §3.4). `order` is its heading's
 * level, and `extraColumns` go between the donor and the amount: the race page's per-candidate
 * breakdown.
 */
function TopDonors<T extends TopDonor>({
  jurisdiction,
  cycle,
  order,
  rows,
  emptyMessage,
  extraColumns = [],
}: {
  jurisdiction: string;
  cycle: number;
  order: 2 | 3;
  rows: T[];
  emptyMessage: string;
  extraColumns?: Column<T>[];
}) {
  if (!useDonorsLoaded(jurisdiction, cycle)) return null;
  return (
    <section aria-labelledby="top-donors">
      <Title order={order} id="top-donors" mb="sm">
        Top donors
      </Title>
      <DataTable<T>
        // Keyed, so the sort starts over in another cycle.
        key={cycle}
        columns={[rankColumn, donorColumn, ...extraColumns, amountColumn]}
        rows={rows}
        rowKey={(donor) => String(donor.donor_id)}
        emptyMessage={emptyMessage}
      />
    </section>
  );
}

export default TopDonors;
