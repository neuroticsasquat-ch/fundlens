import { Anchor, Badge, Group, Text } from "@mantine/core";
import { Link } from "react-router";
import type { CandidateLoan, Loan } from "../api/client";
import DataTable from "./DataTable";
import type { Column } from "./DataTable";
import { DASH, isoDate, money } from "./format";

const lenderColumn: Column<Loan> = {
  key: "lender",
  header: "Lender",
  render: (loan) => (
    <Group gap="xs" wrap="nowrap">
      <Text span>{loan.lender_name ?? DASH}</Text>
      {loan.is_candidate_loan && (
        <Badge variant="light" color="gray" title="A loan from the candidate or their own funds">
          Candidate&apos;s own
        </Badge>
      )}
    </Group>
  ),
  sortValue: (loan) => loan.lender_name,
};

const committeeColumn: Column<CandidateLoan> = {
  key: "committee",
  header: "Committee",
  render: (loan) => (
    <Anchor component={Link} to={`/committee/${loan.committee_id}`}>
      {loan.committee_name ?? loan.committee_id}
    </Anchor>
  ),
  sortValue: (loan) => loan.committee_name ?? loan.committee_id,
};

const termColumns: Column<Loan>[] = [
  {
    key: "original",
    header: "Original amount",
    align: "right",
    render: (loan) => money(loan.original_amount),
    sortValue: (loan) => loan.original_amount,
  },
  {
    key: "balance",
    header: "Balance owed",
    align: "right",
    render: (loan) => money(loan.balance),
    sortValue: (loan) => loan.balance,
  },
  {
    key: "as-of",
    header: "As of",
    render: (loan) => isoDate(loan.balance_as_of),
    sortValue: (loan) => loan.balance_as_of,
  },
  {
    key: "incurred",
    header: "Incurred",
    render: (loan) => isoDate(loan.incurred_date),
    sortValue: (loan) => loan.incurred_date,
  },
  {
    key: "due",
    header: "Due",
    render: (loan) => isoDate(loan.due_date),
    sortValue: (loan) => loan.due_date,
  },
  {
    key: "rate",
    header: "Interest rate",
    render: (loan) => loan.interest_rate ?? DASH,
  },
];

/**
 * A committee's loans (Schedule C), each at its latest reported balance (every-FEC-dollar spec §9):
 * what was lent and what is still owed, never a receipt. `withCommittee` adds the committee the
 * loan was made to, for a candidate's page, where it is any of their committees'.
 */
function LoansTable({ loans, withCommittee = false }: { loans: Loan[]; withCommittee?: boolean }) {
  const columns = withCommittee
    ? [lenderColumn, committeeColumn as Column<Loan>, ...termColumns]
    : [lenderColumn, ...termColumns];
  return (
    <DataTable<Loan>
      columns={columns}
      rows={loans}
      rowKey={(loan) =>
        [
          "committee_id" in loan ? loan.committee_id : "",
          loan.lender_name,
          loan.incurred_date,
          loan.original_amount,
        ].join("|")
      }
    />
  );
}

export default LoansTable;
