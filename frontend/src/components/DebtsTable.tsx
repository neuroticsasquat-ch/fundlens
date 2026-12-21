import type { Debt } from "../api/client";
import DataTable from "./DataTable";
import type { Column } from "./DataTable";
import { DASH, isoDate, money } from "./format";

const COLUMNS: Column<Debt>[] = [
  {
    key: "creditor",
    header: "Creditor",
    render: (debt) => debt.creditor_name ?? DASH,
    sortValue: (debt) => debt.creditor_name,
  },
  {
    key: "purpose",
    header: "Purpose",
    render: (debt) => debt.purpose ?? DASH,
    sortValue: (debt) => debt.purpose,
  },
  {
    key: "balance",
    header: "Balance owed",
    align: "right",
    render: (debt) => money(debt.balance),
    sortValue: (debt) => debt.balance,
  },
  {
    key: "as-of",
    header: "As of",
    render: (debt) => isoDate(debt.balance_as_of),
    sortValue: (debt) => debt.balance_as_of,
  },
];

/**
 * A committee's debts (Schedule D), each at its latest reported balance (every-FEC-dollar spec §9):
 * what it owes and to whom, as filed, never a receipt or part of a total.
 */
function DebtsTable({ debts }: { debts: Debt[] }) {
  return (
    <DataTable<Debt>
      columns={COLUMNS}
      rows={debts}
      rowKey={(debt) => [debt.creditor_name, debt.purpose].join("|")}
    />
  );
}

export default DebtsTable;
