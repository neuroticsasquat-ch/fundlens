import { Anchor } from "@mantine/core";
import { Link } from "react-router";
import type { CandidateBundler } from "../api/client";
import DataTable from "./DataTable";
import type { Column } from "./DataTable";
import { DASH, isoDate, money } from "./format";

const place = (bundler: CandidateBundler) =>
  [bundler.city, bundler.state].filter((part) => part).join(", ");

const COLUMNS: Column<CandidateBundler>[] = [
  {
    key: "bundler",
    header: "Bundler",
    render: (bundler) => bundler.bundler_name ?? DASH,
    sortValue: (bundler) => bundler.bundler_name,
  },
  {
    key: "committee",
    header: "Committee",
    render: (bundler) => (
      <Anchor component={Link} to={`/committee/${bundler.committee_id}`}>
        {bundler.committee_name ?? bundler.committee_id}
      </Anchor>
    ),
    sortValue: (bundler) => bundler.committee_name ?? bundler.committee_id,
  },
  {
    key: "amount",
    header: "Amount bundled",
    align: "right",
    render: (bundler) => money(bundler.amount),
    sortValue: (bundler) => bundler.amount,
  },
  {
    key: "period",
    header: "Report through",
    render: (bundler) => isoDate(bundler.coverage_end),
    sortValue: (bundler) => bundler.coverage_end,
  },
  {
    key: "employer",
    header: "Employer",
    render: (bundler) => bundler.employer ?? DASH,
    sortValue: (bundler) => bundler.employer,
  },
  {
    key: "place",
    header: "Location",
    render: (bundler) => place(bundler) || DASH,
    sortValue: place,
  },
];

/**
 * The lobbyists and registrants a candidate's committees name on Form 3L (every-FEC-dollar spec
 * §9): who bundled, for which committee, and how much, one row per report that names them. The
 * gifts are already in the individuals' contributions, so an amount here is context and never part
 * of a total.
 */
function BundlersTable({ bundlers }: { bundlers: CandidateBundler[] }) {
  // Two lines of one report can be alike in every field shown, so a repeat is numbered.
  const seen = new Map<string, number>();
  const keys = new Map<CandidateBundler, string>();
  for (const bundler of bundlers) {
    const base = [
      bundler.committee_id,
      bundler.bundler_name,
      bundler.coverage_end,
      bundler.amount,
      bundler.employer,
    ].join("|");
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    keys.set(bundler, `${base}|${count}`);
  }
  return (
    <DataTable<CandidateBundler>
      columns={COLUMNS}
      rows={bundlers}
      rowKey={(bundler) => keys.get(bundler) ?? ""}
    />
  );
}

export default BundlersTable;
