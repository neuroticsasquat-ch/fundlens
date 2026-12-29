import { Anchor, Button, Group, List, Select, Stack, Text, Title } from "@mantine/core";
import { useMemo, useState } from "react";
import { Link, Navigate, useLocation, useParams, useSearchParams } from "react-router";
import { $api } from "../api/client";
import type {
  Contribution,
  Donor,
  DonorCycle,
  DonorJurisdiction,
  DonorTopRecipient,
} from "../api/client";
import { CONTRIBUTION_PAGES } from "../api/contributions";
import { useStates } from "../api/states";
import ContributionsTable from "../components/ContributionsTable";
import {
  amountColumn,
  dateColumn,
  employerColumn,
  notesColumn,
} from "../components/contributionColumns";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import { count, DASH, money } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { donorName } from "../domain/donors";
import { jurisdictionName } from "../domain/jurisdictions";
import { parseCycle } from "../shell/cycleTarget";
import CycleTotalsChart from "./CycleTotalsChart";
import type { CycleSeries } from "./cycleTotalsOption";
import NotFound from "./NotFound";
import { RECIPIENT_COLUMNS } from "./recipientColumns";

// The API's `donor_id`: a positive integer. Anything else is no donor at all.
const DONOR_ID = /^[1-9][0-9]*$/;

const JURISDICTION_COLUMNS: Column<DonorJurisdiction>[] = [
  {
    key: "jurisdiction",
    header: "Jurisdiction",
    render: (row) => jurisdictionName(row.jurisdiction),
  },
  {
    key: "contributions",
    header: "Contributions",
    align: "right",
    render: (row) => count(row.contribution_count),
  },
  { key: "amount", header: "Given", align: "right", render: (row) => money(row.amount) },
];

/** A donor's giving in one cycle: in all, and in each jurisdiction they gave in. */
type CycleGiving = {
  cycle: number;
  contribution_count: number;
  amount: number;
  byJurisdiction: Record<string, number>;
};

/** The API's row per jurisdiction and cycle as a row per cycle, in the order they came. */
function givingByCycle(rows: DonorCycle[]): CycleGiving[] {
  const cycles = new Map<number, CycleGiving>();
  for (const { cycle, jurisdiction, amount, contribution_count } of rows) {
    const giving = cycles.get(cycle) ?? {
      cycle,
      contribution_count: 0,
      amount: 0,
      byJurisdiction: {},
    };
    giving.contribution_count += contribution_count;
    giving.amount += amount;
    giving.byJurisdiction[jurisdiction] = amount;
    cycles.set(cycle, giving);
  }
  return [...cycles.values()];
}

// Null for a cycle they gave nothing there in: a dash, not $0, since fundlens may not hold that
// cycle of the jurisdiction.
const givenIn = (jurisdiction: string) => (row: CycleGiving) =>
  row.byJurisdiction[jurisdiction] ?? null;

/** The by-cycle table's columns: with two jurisdictions or more, one of each before their total. */
function cycleColumns(jurisdictions: string[]): Column<CycleGiving>[] {
  const split = jurisdictions.length > 1;
  return [
    {
      key: "cycle",
      header: "Cycle",
      render: (row) => row.cycle,
      sortValue: (row) => row.cycle,
    },
    {
      key: "contributions",
      header: "Contributions",
      align: "right",
      render: (row) => count(row.contribution_count),
      sortValue: (row) => row.contribution_count,
    },
    ...(split ? jurisdictions : []).map(
      (jurisdiction): Column<CycleGiving> => ({
        key: jurisdiction,
        header: jurisdictionName(jurisdiction),
        align: "right",
        render: (row) => money(givenIn(jurisdiction)(row)),
        sortValue: givenIn(jurisdiction),
      }),
    ),
    {
      key: "amount",
      header: split ? "Total" : "Given",
      align: "right",
      render: (row) => money(row.amount),
      sortValue: (row) => row.amount,
    },
  ];
}

/** The by-cycle chart's bars: one part, or one for each of two jurisdictions or more. */
function cycleSeries(jurisdictions: string[]): CycleSeries<CycleGiving>[] {
  if (jurisdictions.length <= 1) return [{ name: "Given", value: (row) => row.amount }];
  return jurisdictions.map((jurisdiction) => ({
    name: jurisdictionName(jurisdiction),
    value: givenIn(jurisdiction),
  }));
}

/** Whose a top recipient or a gift is, for a donor to more than one jurisdiction. */
const jurisdictionColumn: Column<{ jurisdiction: string }> = {
  key: "jurisdiction",
  header: "Jurisdiction",
  render: (row) => jurisdictionName(row.jurisdiction),
};

// After the recipient's kind, before the amount.
const SPLIT_RECIPIENT_COLUMNS: Column<DonorTopRecipient>[] = [
  ...RECIPIENT_COLUMNS.slice(0, -1),
  jurisdictionColumn,
  ...RECIPIENT_COLUMNS.slice(-1),
];

// Stands in for `jurisdictions` in an answer the edge cached before the API gave it (NEU-3136): it
// keeps one for a week, and a deploy purges nothing.
const NOT_GIVEN: DonorJurisdiction[] = [];

const list = new Intl.ListFormat("en-US", { type: "conjunction" });

// The contributions filter's "every cycle" value; the URL leaves `?cycle=` out for it.
const ALL_CYCLES = "all";

/**
 * A donor's `/contributions` request: every cycle, newest first, or one. The name-variant list and
 * the table ask for every cycle the same way, so they share one cached query.
 */
const contributionsInit = (donor_id: number, cycle?: number) => ({
  params: { path: { donor_id }, query: cycle === undefined ? {} : { cycle } },
});

/** One way the donor's contributions report them, and on how many. */
type ReportedVariant = { label: string; contributions: number };

/**
 * The distinct contributor keys among `rows` (name, ZIP5, employer, occupation; CONTEXT.md),
 * written as reported rather than normalized, most contributions first.
 */
function reportedVariants(rows: Contribution[]): ReportedVariant[] {
  const variants = new Map<string, ReportedVariant>();
  for (const row of rows) {
    const zip5 = row.contributor_zip?.slice(0, 5);
    const label = [
      row.contributor_name ?? DASH,
      row.contributor_employer,
      row.contributor_occupation,
      zip5 && `ZIP ${zip5}`,
    ]
      .filter(Boolean)
      .join(" · ");
    const variant = variants.get(label) ?? { label, contributions: 0 };
    variant.contributions += 1;
    variants.set(label, variant);
  }
  return [...variants.values()].sort(
    (a, b) => b.contributions - a.contributions || a.label.localeCompare(b.label),
  );
}

/** `/donor/:id`: one resolved donor, their money by cycle, whom they gave to, and every gift. */
function DonorPage() {
  const raw = useParams().id ?? "";
  if (!DONOR_ID.test(raw)) return <NotFound />;
  const id = Number(raw);
  // Keyed, so a table's sort and the variant list start over on another donor.
  return <DonorView key={id} id={id} />;
}

function DonorView({ id }: { id: number }) {
  const { search, hash } = useLocation();
  // The API answers a merged donor's old id with a 301 to the id it became, which fetch follows.
  const donor = $api.useQuery("get", "/v1/donors/{donor_id}", {
    params: { path: { donor_id: id } },
  });
  usePageTitle(donor.data ? donorName(donor.data) : "Donor");

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={donor}
        notFound={
          <Stack>
            <Title order={1}>No donor {id}</Title>
            <Anchor component={Link} to="/">
              Back to fundlens
            </Anchor>
          </Stack>
        }
      >
        {(data) =>
          // A followed redirect: show the canonical id in the address bar.
          data.donor_id === id ? (
            <DonorDetail donor={data} />
          ) : (
            <Navigate replace to={{ pathname: `/donor/${data.donor_id}`, search, hash }} />
          )
        }
      </QueryStatus>
    </Stack>
  );
}

function DonorDetail({ donor }: { donor: Donor }) {
  const [search, setSearch] = useSearchParams();
  const { jurisdictions = NOT_GIVEN } = donor;
  const giving = useMemo(() => {
    const codes = jurisdictions.map((row) => row.jurisdiction);
    return {
      rows: givingByCycle(donor.cycles),
      columns: cycleColumns(codes),
      series: cycleSeries(codes),
    };
  }, [donor.cycles, jurisdictions]);
  const split = jurisdictions.length > 1;
  const cycles = giving.rows.map((row) => row.cycle);
  const wanted = parseCycle(search.get("cycle") ?? undefined);
  const cycle = wanted !== undefined && cycles.includes(wanted) ? wanted : undefined;
  const showCycle = (value: string) =>
    setSearch(value === ALL_CYCLES ? {} : { cycle: value }, {
      replace: true,
      preventScrollReset: true,
    });

  const place = [donor.city, donor.state].filter(Boolean).join(", ");
  const span =
    donor.first_cycle === donor.last_cycle
      ? `in ${donor.first_cycle}`
      : `${donor.first_cycle}–${donor.last_cycle}`;

  // A recipient's name, from the top-recipient list, for the contributions table.
  const columns = useMemo(() => {
    const names = new Map(
      donor.top_recipients.map((row) => [`${row.recipient_kind}/${row.recipient_id}`, row.name]),
    );
    const recipient: Column<Contribution> = {
      key: "recipient",
      header: "Recipient",
      render: (row) => {
        const to = row.candidate_id
          ? `candidate/${row.candidate_id}`
          : `committee/${row.recipient_committee_id}`;
        return (
          <Anchor component={Link} to={`/${to}`}>
            {names.get(to) ?? row.candidate_id ?? row.recipient_committee_id}
          </Anchor>
        );
      },
    };
    return [
      dateColumn,
      { key: "cycle", header: "Cycle", render: (row: Contribution) => row.cycle },
      ...(split ? [jurisdictionColumn] : []),
      recipient,
      {
        key: "reported-as",
        header: "Reported as",
        render: (row: Contribution) => row.contributor_name ?? DASH,
      },
      employerColumn,
      amountColumn,
      notesColumn,
    ];
  }, [donor.top_recipients, split]);

  return (
    <Stack gap="xl">
      <Stack gap={4}>
        <Title order={1}>{donorName(donor)}</Title>
        <Text c="dimmed">
          {[donor.employer, donor.occupation, place].filter(Boolean).join(" · ") || DASH}
        </Text>
        <Text>
          {money(donor.total_all_cycles)} given {span}
          {jurisdictions.length === 1 && ` · ${jurisdictionName(jurisdictions[0].jurisdiction)}`}
        </Text>
        <CoveredJurisdictions jurisdictions={jurisdictions} />
        <NameVariants donor={donor} />
      </Stack>
      {split && (
        <section aria-labelledby="by-jurisdiction">
          <Title order={2} id="by-jurisdiction" mb="sm">
            Total by jurisdiction
          </Title>
          <DataTable
            columns={JURISDICTION_COLUMNS}
            rows={jurisdictions}
            rowKey={(row) => row.jurisdiction}
            // The split is what the page is for, so its amounts are in sight on a phone.
            minWidth={0}
          />
        </section>
      )}
      <section aria-labelledby="by-cycle">
        <Title order={2} id="by-cycle" mb="sm">
          Totals by cycle
        </Title>
        {donor.cycles.length === 0 ? (
          <Text c="dimmed">No money is recorded for this donor in any cycle.</Text>
        ) : (
          <Stack gap="md">
            <CycleTotalsChart rows={giving.rows} series={giving.series} />
            <DataTable
              columns={giving.columns}
              rows={giving.rows}
              rowKey={(row) => String(row.cycle)}
            />
          </Stack>
        )}
      </section>
      <section aria-labelledby="top-recipients">
        <Title order={2} id="top-recipients" mb="sm">
          Top recipients
        </Title>
        <DataTable
          columns={split ? SPLIT_RECIPIENT_COLUMNS : RECIPIENT_COLUMNS}
          rows={donor.top_recipients}
          rowKey={(row) => `${row.recipient_kind}-${row.recipient_id}`}
          emptyMessage="No counted contributions to candidates or committees."
        />
      </section>
      <section aria-labelledby="contributions">
        <Group justify="space-between" align="flex-end" mb="sm">
          <Title order={2} id="contributions">
            Contributions
          </Title>
          <Select
            aria-label="Contributions cycle"
            data={[
              { value: ALL_CYCLES, label: "All cycles" },
              ...cycles.map((c) => ({ value: String(c), label: String(c) })),
            ]}
            value={cycle === undefined ? ALL_CYCLES : String(cycle)}
            onChange={(value) => value && showCycle(value)}
            allowDeselect={false}
            w={140}
          />
        </Group>
        <DonorContributions
          // Keyed, so another cycle's pages start from the first.
          key={cycle ?? ALL_CYCLES}
          id={donor.donor_id}
          cycle={cycle}
          columns={columns}
        />
      </section>
    </Stack>
  );
}

/**
 * What a donor's total covers, so that it is not taken for everything the person ever gave:
 * federal giving, and each live state's from its first cycle here, once its donors are loaded or
 * this donor has money there. A state whose coverage lacks donors may have them in some cycles, so
 * it is said to be matched in part. Nothing until the states are known.
 */
function CoveredJurisdictions({ jurisdictions }: { jurisdictions: DonorJurisdiction[] }) {
  const states = useStates();
  if (!states.data) return null;
  const given = jurisdictions.map((row) => row.jurisdiction);
  const covered = states.data.filter(
    ({ code, loaded }) => loaded.includes("donor") || given.includes(code),
  );
  const partly = states.data.filter(({ loaded }) => !loaded.includes("donor"));
  const giving = covered.map(
    ({ name, cycles }) => `${name} giving from the ${Math.min(...cycles)} cycle on`,
  );
  const elsewhere = states.data.length > 0 ? "any other state" : "any state";
  return (
    <Text size="sm" c="dimmed">
      The total covers {list.format(["federal giving", ...giving])}.{" "}
      {partly.length > 0 &&
        `Not all giving in ${list.format(partly.map(({ name }) => name))} is matched to donors yet. `}
      Giving in {elsewhere} is not in it.
    </Text>
  );
}

/**
 * "Appears under N name variants" (gold's contributor-key count), and a disclosure listing how
 * the contributions loaded so far write the donor. It asks for them only once opened.
 */
function NameVariants({ donor }: { donor: Donor }) {
  const [opened, setOpened] = useState(false);
  const contributions = $api.useInfiniteQuery(
    "get",
    "/v1/donors/{donor_id}/contributions",
    contributionsInit(donor.donor_id),
    { ...CONTRIBUTION_PAGES, enabled: opened },
  );
  const rows = contributions.data?.pages.flatMap((page) => page.contributions) ?? [];
  const variants = reportedVariants(rows);
  const n = donor.contributor_key_count;

  return (
    <Stack gap={4} align="flex-start">
      <Group gap="xs">
        <Text>
          Appears under {count(n)} name {n === 1 ? "variant" : "variants"}
        </Text>
        <Button
          variant="subtle"
          size="compact-sm"
          aria-expanded={opened}
          aria-controls="name-variants"
          onClick={() => setOpened((open) => !open)}
        >
          {opened ? "Hide" : "Show as reported"}
        </Button>
      </Group>
      {opened && (
        <Stack gap={4} id="name-variants">
          <QueryStatus query={contributions}>
            {() => (
              <>
                <List size="sm" aria-label="Name variants as reported">
                  {variants.map((variant) => (
                    <List.Item key={variant.label}>
                      {variant.label}{" "}
                      <Text span c="dimmed" size="sm">
                        ({count(variant.contributions)})
                      </Text>
                    </List.Item>
                  ))}
                </List>
                <Text size="xs" c="dimmed">
                  As written on {contributions.hasNextPage ? "the newest " : ""}
                  {count(rows.length)} {rows.length === 1 ? "contribution" : "contributions"};
                  spellings that normalize alike, such as a comma or a suffix, are one variant.
                </Text>
              </>
            )}
          </QueryStatus>
        </Stack>
      )}
    </Stack>
  );
}

function DonorContributions({
  id,
  cycle,
  columns,
}: {
  id: number;
  cycle: number | undefined;
  columns: Column<Contribution>[];
}) {
  const contributions = $api.useInfiniteQuery(
    "get",
    "/v1/donors/{donor_id}/contributions",
    contributionsInit(id, cycle),
    CONTRIBUTION_PAGES,
  );
  return (
    <ContributionsTable
      query={contributions}
      columns={columns}
      emptyMessage={
        cycle === undefined
          ? "No itemized contributions from this donor."
          : `No itemized contributions from this donor in ${cycle}.`
      }
    />
  );
}

export default DonorPage;
