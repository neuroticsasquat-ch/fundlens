import { Anchor, Stack, Text, Title } from "@mantine/core";
import { useMemo } from "react";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { Payee, PayeeCycle, PayeeJurisdiction, PayeeTopPayer } from "../api/client";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import { count, DASH, money } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { FEDERAL, jurisdictionName } from "../domain/jurisdictions";
import CycleHeading from "./CycleHeading";
import CycleTotalsChart from "./CycleTotalsChart";
import type { CycleSeries } from "./cycleTotalsOption";
import { useScrollToHash, useShownCycle } from "./entityCycle";
import NotFound from "./NotFound";

// A `payee_id`: the first 16 hexadecimal characters, lower case, of the SHA-256 of the payee key
// (every-FEC-dollar spec §5.4). Anything else is no payee at all.
const PAYEE_ID = /^[0-9a-f]{16}$/;

const JURISDICTION_COLUMNS: Column<PayeeJurisdiction>[] = [
  {
    key: "jurisdiction",
    header: "Jurisdiction",
    render: (row) => jurisdictionName(row.jurisdiction),
  },
  { key: "total", header: "Paid", align: "right", render: (row) => money(row.total) },
];

/** What a payee was paid in one cycle: in all, and by each jurisdiction's committees. */
type CyclePaid = {
  cycle: number;
  committee_count: number;
  total: number;
  byJurisdiction: Record<string, number>;
};

/** The API's row per jurisdiction and cycle as a row per cycle, in the order they came. */
function paidByCycle(rows: PayeeCycle[]): CyclePaid[] {
  const cycles = new Map<number, CyclePaid>();
  for (const { cycle, jurisdiction, total, committee_count } of rows) {
    const paid = cycles.get(cycle) ?? { cycle, committee_count: 0, total: 0, byJurisdiction: {} };
    // A committee is of one jurisdiction, so none is counted twice.
    paid.committee_count += committee_count;
    paid.total += total;
    paid.byJurisdiction[jurisdiction] = total;
    cycles.set(cycle, paid);
  }
  return [...cycles.values()];
}

// Null for a cycle no committee of it paid the payee in: a dash, not $0, since fundlens may not
// hold that cycle of the jurisdiction.
const paidIn = (jurisdiction: string) => (row: CyclePaid) =>
  row.byJurisdiction[jurisdiction] ?? null;

/** The by-cycle table's columns: with two jurisdictions or more, one of each before their total. */
function cycleColumns(jurisdictions: string[]): Column<CyclePaid>[] {
  const split = jurisdictions.length > 1;
  return [
    {
      key: "cycle",
      header: "Cycle",
      render: (row) => row.cycle,
      sortValue: (row) => row.cycle,
    },
    {
      key: "committees",
      header: "Committees paying",
      align: "right",
      render: (row) => count(row.committee_count),
      sortValue: (row) => row.committee_count,
    },
    ...(split ? jurisdictions : []).map(
      (jurisdiction): Column<CyclePaid> => ({
        key: jurisdiction,
        header: jurisdictionName(jurisdiction),
        align: "right",
        render: (row) => money(paidIn(jurisdiction)(row)),
        sortValue: paidIn(jurisdiction),
      }),
    ),
    {
      key: "total",
      header: split ? "Total" : "Paid",
      align: "right",
      render: (row) => money(row.total),
      sortValue: (row) => row.total,
    },
  ];
}

/** The by-cycle chart's bars: one part, or one for each of two jurisdictions or more. */
function cycleSeries(jurisdictions: string[]): CycleSeries<CyclePaid>[] {
  if (jurisdictions.length <= 1) return [{ name: "Paid", value: (row) => row.total }];
  return jurisdictions.map((jurisdiction) => ({
    name: jurisdictionName(jurisdiction),
    value: paidIn(jurisdiction),
  }));
}

// Stands in for `jurisdictions` in an answer the edge cached before the API gave it (NEU-3144): it
// keeps one for a week, and a deploy purges nothing.
const NOT_GIVEN: PayeeJurisdiction[] = [];

const PAYER_COLUMNS: Column<PayeeTopPayer>[] = [
  {
    key: "rank",
    header: "Rank",
    align: "right",
    render: (payer) => count(payer.rank),
    sortValue: (payer) => payer.rank,
  },
  {
    key: "committee",
    header: "Committee",
    render: (payer) => (
      <Anchor component={Link} to={`/committee/${payer.committee_id}`}>
        {payer.committee_name ?? payer.committee_id}
      </Anchor>
    ),
  },
  {
    // The candidate the committee's payments are credited to; none for a PAC or a party.
    key: "candidate",
    header: "Candidate",
    render: (payer) =>
      payer.candidate_id === null ? (
        DASH
      ) : (
        <Anchor component={Link} to={`/candidate/${payer.candidate_id}`}>
          {payer.candidate_name ?? payer.candidate_id}
        </Anchor>
      ),
  },
  {
    key: "amount",
    header: "Amount",
    align: "right",
    render: (payer) => money(payer.amount),
    sortValue: (payer) => payer.amount,
  },
];

/** `/payee/:payeeId`: what committees paid one payee in every cycle, and who paid it most in one. */
function PayeePage() {
  const raw = useParams().payeeId ?? "";
  if (!PAYEE_ID.test(raw)) return <NotFound />;
  // Keyed, so a table's sort starts over on another payee.
  return <PayeeView key={raw} id={raw} />;
}

function PayeeView({ id }: { id: string }) {
  // Without `cycle`, the API's top payers are its last cycle's, the one the page shows first.
  const payee = $api.useQuery("get", "/v1/payees/{payee_id}", {
    params: { path: { payee_id: id } },
  });
  usePageTitle(payee.data ? payee.data.display_name : "Payee");

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={payee}
        notFound={
          <Stack>
            <Title order={1}>No payee {id}</Title>
            <Text>
              A person, or a name that names nobody such as petty cash, has no payee page.
            </Text>
            <Anchor component={Link} to="/">
              Back to fundlens
            </Anchor>
          </Stack>
        }
      >
        {(data) => <PayeeDetail payee={data} />}
      </QueryStatus>
    </Stack>
  );
}

function PayeeDetail({ payee }: { payee: Payee }) {
  useScrollToHash();
  const { jurisdictions = NOT_GIVEN } = payee;
  const paid = useMemo(() => {
    const codes = jurisdictions.map((row) => row.jurisdiction);
    return {
      rows: paidByCycle(payee.cycles),
      columns: cycleColumns(codes),
      series: cycleSeries(codes),
    };
  }, [payee.cycles, jurisdictions]);
  const cycles = paid.rows.map((row) => row.cycle);
  const [cycle, showCycle] = useShownCycle(cycles);
  const place = [payee.city, payee.state].filter(Boolean).join(", ");
  const span =
    payee.first_cycle === payee.last_cycle
      ? `in ${payee.first_cycle}`
      : `${payee.first_cycle}–${payee.last_cycle}`;

  return (
    <Stack gap="xl">
      <Stack gap={4}>
        <Title order={1}>{payee.display_name}</Title>
        <Text c="dimmed">{place || DASH}</Text>
        <Text>
          {money(payee.total_all_cycles)} paid by committees {span}
          {jurisdictions.length === 1 && ` · ${jurisdictionName(jurisdictions[0].jurisdiction)}`}
        </Text>
        <Text size="sm" c="dimmed">
          Grouped by reported payee name; spellings are merged, but different businesses with the
          same name are not told apart.{" "}
          <Anchor component={Link} to="/methodology" inherit>
            Methodology
          </Anchor>
        </Text>
      </Stack>
      {jurisdictions.length > 1 && (
        <section aria-labelledby="by-jurisdiction">
          <Title order={2} id="by-jurisdiction" mb="sm">
            Total by jurisdiction
          </Title>
          <DataTable
            columns={JURISDICTION_COLUMNS}
            rows={jurisdictions}
            rowKey={(row) => row.jurisdiction}
            // The split is in sight on a phone, as a donor's is.
            minWidth={0}
          />
          <Text size="sm" c="dimmed" mt="sm">
            The two are not quite alike: a state&apos;s figure includes loans repaid and gifts to
            other committees, which the FEC reports apart from operating expenditures.
          </Text>
        </section>
      )}
      <section aria-labelledby="by-cycle">
        <Title order={2} id="by-cycle" mb="sm">
          Totals by cycle
        </Title>
        {payee.cycles.length === 0 ? (
          <Text c="dimmed">No payments to this payee are recorded in any cycle.</Text>
        ) : (
          <Stack gap="md">
            <CycleTotalsChart rows={paid.rows} series={paid.series} />
            <DataTable
              columns={paid.columns}
              rows={paid.rows}
              rowKey={(row) => String(row.cycle)}
              rowProps={(row) => ({ id: `cycle-${row.cycle}` })}
            />
          </Stack>
        )}
      </section>
      {cycle !== undefined && (
        <section aria-labelledby="in-cycle">
          <Stack gap="lg">
            <CycleHeading cycles={cycles} cycle={cycle} onChange={showCycle} />
            <PaidBy payee={payee} cycle={cycle} split={jurisdictions.length > 1} />
          </Stack>
        </section>
      )}
    </Stack>
  );
}

/**
 * The committees that paid the payee most in `cycle`, a list for each jurisdiction where the payee
 * is `split` between two or more, since each is ranked apart. The page's own response has its last
 * cycle's; another cycle's is asked for when it is shown.
 */
function PaidBy({ payee, cycle, split }: { payee: Payee; cycle: number; split: boolean }) {
  const other = $api.useQuery(
    "get",
    "/v1/payees/{payee_id}",
    { params: { path: { payee_id: payee.payee_id }, query: { cycle } } },
    { enabled: cycle !== payee.cycle },
  );
  const table = (payers: PayeeTopPayer[]) => (
    <DataTable
      // Keyed, so the sort starts over in another cycle.
      key={cycle}
      columns={PAYER_COLUMNS}
      rows={payers}
      rowKey={(row) => row.committee_id}
      emptyMessage={`No committee paid this payee in ${cycle}.`}
    />
  );
  const lists = (payers: PayeeTopPayer[]) => {
    // An answer cached before payers had a jurisdiction holds federal ones alone.
    const codeOf = ({ jurisdiction = FEDERAL }: PayeeTopPayer) => jurisdiction;
    const paying = [...new Set(payers.map(codeOf))];
    // Another cycle's answer can be newer than the page's own, and hold a jurisdiction it lacks.
    if (paying.length === 0 || (!split && paying.length === 1)) return table(payers);
    return (
      <Stack gap="lg">
        {paying.map((code) => (
          <section key={code} aria-labelledby={`paid-by-${code}`}>
            <Title order={4} id={`paid-by-${code}`} mb="sm">
              {jurisdictionName(code)} committees
            </Title>
            {table(payers.filter((payer) => codeOf(payer) === code))}
          </section>
        ))}
      </Stack>
    );
  };

  return (
    <section aria-labelledby="paid-by">
      <Title order={3} id="paid-by" mb="sm">
        Paid by
      </Title>
      {cycle === payee.cycle ? (
        lists(payee.top_payers)
      ) : (
        <QueryStatus query={other}>{(data) => lists(data.top_payers)}</QueryStatus>
      )}
    </section>
  );
}

export default PayeePage;
