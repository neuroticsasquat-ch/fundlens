import { Anchor, Stack, Text, Title } from "@mantine/core";
import type { UseQueryResult } from "@tanstack/react-query";
import { Link } from "react-router";
import type { PayeeLookupGroup, PayeeLookupResult } from "../api/client";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import { count, DASH, money } from "../components/format";

const COLUMNS: Column<PayeeLookupGroup>[] = [
  { key: "cycle", header: "Cycle", render: (row) => row.cycle, sortValue: (row) => row.cycle },
  {
    key: "committee",
    header: "Committee",
    // To that cycle on the committee's page, where its itemized spending lists each payment.
    render: (row) => (
      <Anchor component={Link} to={`/committee/${row.committee_id}?cycle=${row.cycle}`}>
        {row.committee_name ?? row.committee_id}
      </Anchor>
    ),
    sortValue: (row) => row.committee_name ?? row.committee_id,
  },
  { key: "city", header: "City", render: (row) => row.city ?? DASH, sortValue: (row) => row.city },
  {
    key: "state",
    header: "State",
    render: (row) => row.state ?? DASH,
    sortValue: (row) => row.state,
  },
  {
    key: "amount",
    header: "Amount",
    align: "right",
    render: (row) => money(row.amount),
    sortValue: (row) => row.amount,
  },
  {
    key: "payments",
    header: "Payments",
    align: "right",
    render: (row) => count(row.payment_count),
    sortValue: (row) => row.payment_count,
  },
];

/**
 * The key's most-paid spelling, as near as the response tells: each group gives only its own
 * most-paid spelling, so a group's whole amount counts for that one, and only the groups shown
 * (the API keeps the newest) are counted. Ties by name.
 */
function mostPaidName(groups: PayeeLookupGroup[]): string | undefined {
  const byName = new Map<string, number>();
  for (const group of groups) byName.set(group.name, (byName.get(group.name) ?? 0) + group.amount);
  return [...byName].sort(([a, x], [b, y]) => y - x || a.localeCompare(b))[0]?.[0];
}

function LookupBlock({ result, id }: { result: PayeeLookupResult; id: string }) {
  const heading = mostPaidName(result.groups) ?? result.payee_key;
  // The API caps a key's groups, newest cycle first; `group_count` is how many it had.
  const capped = result.groups.length < result.group_count;
  return (
    <section aria-labelledby={id}>
      <Title order={3} id={id}>
        {heading}
      </Title>
      <Text size="sm" c="dimmed" mb="xs">
        {money(result.total)} paid under the grouped name {result.payee_key}
        {capped &&
          `; the newest ${count(result.groups.length)} of ${count(result.group_count)} committees and cycles shown`}
      </Text>
      <DataTable
        columns={COLUMNS}
        rows={result.groups}
        rowKey={(row) => `${row.cycle}:${row.committee_id}`}
      />
    </section>
  );
}

/**
 * The `/search` page's "Paid by committees" section (ADR-0013): payee keys with no page that
 * match the query, each with every committee that paid it in each cycle. Shown only when some
 * key matched; it is not in the header typeahead, which lists things with pages.
 */
function PaidByCommittees({ query }: { query: UseQueryResult<PayeeLookupResult[], unknown> }) {
  if (query.isPending || (query.isSuccess && query.data.length === 0)) return null;
  return (
    <section aria-labelledby="paid-by-committees">
      <Title order={2} id="paid-by-committees" mb="xs">
        Paid by committees
      </Title>
      <QueryStatus query={query}>
        {(results) => (
          <Stack gap="lg">
            <Text>
              Payments by committees to names with no page on fundlens, grouped by the name filers
              reported. A name is not a person: one name can be two people, and one person written
              two ways is two names. To check a payment, open the committee’s itemized spending.
            </Text>
            {/* Ids by position: two keys can differ only in punctuation an id would drop. */}
            {results.map((result, index) => (
              <LookupBlock key={result.payee_key} result={result} id={`lookup-${index}`} />
            ))}
          </Stack>
        )}
      </QueryStatus>
    </section>
  );
}

export default PaidByCommittees;
