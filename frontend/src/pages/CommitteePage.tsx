import { Anchor, Badge, Group, Stack, Tabs, Text, Title } from "@mantine/core";
import { useMemo } from "react";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type {
  Committee,
  CommitteeBallotMeasure,
  CommitteeCycle,
  TopOrganization,
} from "../api/client";
import { CONTRIBUTION_PAGES, INDEPENDENT_EXPENDITURE_PAGES } from "../api/contributions";
import { columnsWithFigures } from "../components/columns";
import ContributionsTable from "../components/ContributionsTable";
import { CycleCoverageNote } from "../components/CoverageNote";
import DataTable from "../components/DataTable";
import DebtsTable from "../components/DebtsTable";
import IndependentExpendituresTable from "../components/IndependentExpendituresTable";
import LoansTable from "../components/LoansTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import SideBadge from "../components/SideBadge";
import TopDonors from "../components/TopDonors";
import { count, money } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { measureName, measurePath } from "../domain/ballotMeasures";
import { committeeDesignation, committeeType } from "../domain/committees";
import { FEDERAL, regulator, regulatorId } from "../domain/jurisdictions";
import { stateName } from "../domain/states";
import { partyColour } from "../theme";
import CycleHeading from "./CycleHeading";
import CommitteeSpending from "./CommitteeSpending";
import CycleTotalsChart from "./CycleTotalsChart";
import type { CycleSeries } from "./cycleTotalsOption";
import { useScrollToHash, useShownCycle } from "./entityCycle";
import { RECIPIENT_COLUMNS } from "./recipientColumns";
import ReportedPanel from "./ReportedPanel";

const ORGANIZATIONS_COLUMN: Column<CommitteeCycle> = {
  key: "organizations",
  header: "From organizations",
  align: "right",
  render: (row) => money(row.total_from_organizations),
  sortValue: (row) => row.total_from_organizations,
};

const CYCLE_COLUMNS: Column<CommitteeCycle>[] = [
  {
    key: "cycle",
    header: "Cycle",
    render: (row) => row.cycle,
    sortValue: (row) => row.cycle,
  },
  {
    key: "individual",
    header: "From individuals",
    align: "right",
    render: (row) => money(row.total_individual),
    sortValue: (row) => row.total_individual,
  },
  {
    key: "committees",
    header: "From committees",
    align: "right",
    render: (row) => money(row.total_from_committees),
    sortValue: (row) => row.total_from_committees,
  },
  {
    key: "self",
    header: "Self-funding",
    align: "right",
    render: (row) => money(row.self_funding),
    sortValue: (row) => row.self_funding,
  },
  {
    key: "to-candidates",
    header: "To candidates",
    align: "right",
    render: (row) => money(row.total_to_candidates),
    sortValue: (row) => row.total_to_candidates,
  },
];

const CYCLE_SERIES: CycleSeries<CommitteeCycle>[] = [
  { name: "From individuals", value: (row) => row.total_individual },
  { name: "From committees", value: (row) => row.total_from_committees },
  { name: "Self-funding", value: (row) => row.self_funding },
];

const ORGANIZATIONS_SERIES: CycleSeries<CommitteeCycle> = {
  name: "From organizations",
  value: (row) => row.total_from_organizations,
};

const NON_CONTRIBUTION_ACCOUNT_COLUMN: Column<CommitteeCycle> = {
  key: "non-contribution-account",
  header: "Non-contribution account",
  align: "right",
  render: (row) => money(row.total_non_contribution_account),
  sortValue: (row) => row.total_non_contribution_account,
};

// Already netted into "From individuals" and "From organizations", so shown as a column but in no bar
// of the chart, which would count them twice (NEU-2265).
const REFUNDS_COLUMN: Column<CommitteeCycle> = {
  key: "refunds",
  header: "Refunds",
  align: "right",
  render: (row) => money(row.total_refunds),
  sortValue: (row) => row.total_refunds,
};

const NON_CONTRIBUTION_ACCOUNT_SERIES: CycleSeries<CommitteeCycle> = {
  name: "Non-contribution account",
  value: (row) => row.total_non_contribution_account,
};

// Spending for or against candidates, never given to them, so a column after "To candidates" and in
// no bar of the chart, which stacks what the committee received.
const INDEPENDENT_EXPENDITURES_COLUMN: Column<CommitteeCycle> = {
  key: "independent-expenditures",
  header: "Independent expenditures",
  align: "right",
  render: (row) => money(row.ie_total),
  sortValue: (row) => row.ie_total,
};

/**
 * The table's columns and the chart's series: after "From committees", organizations' money, the
 * refunds netted into individuals' and organizations' money, and a hybrid PAC's non-contribution
 * account, each when the committee has any; its independent expenditures last when it made any.
 */
function cycleTotals(
  fromOrganizations: boolean,
  refunds: boolean,
  nonContributionAccount: boolean,
  independentExpenditures: boolean,
) {
  const columns = [
    ...(fromOrganizations ? [ORGANIZATIONS_COLUMN] : []),
    ...(refunds ? [REFUNDS_COLUMN] : []),
    ...(nonContributionAccount ? [NON_CONTRIBUTION_ACCOUNT_COLUMN] : []),
  ];
  const series = [
    ...(fromOrganizations ? [ORGANIZATIONS_SERIES] : []),
    ...(nonContributionAccount ? [NON_CONTRIBUTION_ACCOUNT_SERIES] : []),
  ];
  return {
    columns: [
      ...CYCLE_COLUMNS.slice(0, 3),
      ...columns,
      ...CYCLE_COLUMNS.slice(3),
      ...(independentExpenditures ? [INDEPENDENT_EXPENDITURES_COLUMN] : []),
    ],
    series: [...CYCLE_SERIES.slice(0, 2), ...series, ...CYCLE_SERIES.slice(2)],
  };
}

const ORGANIZATION_COLUMNS: Column<TopOrganization>[] = [
  {
    key: "rank",
    header: "Rank",
    align: "right",
    render: (organization) => count(organization.rank),
    sortValue: (organization) => organization.rank,
  },
  // Plain text: an organization is grouped by name, not resolved, so it has no page (ADR-0011).
  { key: "organization", header: "Organization", render: (organization) => organization.name },
  {
    key: "amount",
    header: "Amount",
    align: "right",
    render: (organization) => money(organization.amount),
    sortValue: (organization) => organization.amount,
  },
];

/**
 * A cycle's receipts from individuals and organizations before refunds, FEC's basis for its
 * itemized figure (NEU-2265). Refunds are 0 or less, so this is never below the net figures' sum.
 */
function gross(row: CommitteeCycle): number {
  return row.total_individual + (row.total_from_organizations ?? 0) - row.total_refunds;
}

// A conduit has no coverage (every-FEC-dollar spec §4.4).
const CONDUIT_COVERAGE =
  "No coverage for a conduit: its reported itemized figure includes the earmarks fundlens counts " +
  "at their recipients.";

/**
 * Who runs the committee in the cycle and what lobbyists bundled to it (every-FEC-dollar spec
 * §7.7): fundlens's flags for the cycle, told apart from the designation the header shows; a
 * leadership PAC's sponsor, linked when fundlens holds them as a candidate; and the bundled
 * total, never added to a receipt figure. Nothing for a committee with none of these, and no
 * bundled total where it is 0 or there are no bundling reports (before 2010).
 */
function CycleRole({ shown }: { shown: CommitteeCycle }) {
  const { sponsor, bundled_total: bundled } = shown;
  const flagged = shown.is_leadership_pac || shown.is_lobbyist_pac;
  if (!flagged && !sponsor && !bundled) return null;
  return (
    <Stack gap="xs">
      {flagged && (
        <Group gap="xs">
          {/* Named with the cycle: the header's designation is one for every cycle (§7.7). */}
          {shown.is_leadership_pac && (
            <Badge variant="light">Leadership PAC in {shown.cycle}</Badge>
          )}
          {shown.is_lobbyist_pac && (
            <Badge variant="light">Lobbyist/registrant PAC in {shown.cycle}</Badge>
          )}
        </Group>
      )}
      {sponsor && (
        <Text>
          Sponsored by{" "}
          {sponsor.candidate_id ? (
            <Anchor component={Link} to={`/candidate/${sponsor.candidate_id}?cycle=${shown.cycle}`}>
              {sponsor.name ?? sponsor.candidate_id}
            </Anchor>
          ) : (
            sponsor.name
          )}
          . Its money is counted as no candidate&apos;s, not even the sponsor&apos;s.
        </Text>
      )}
      {bundled ? (
        <Stack gap={0}>
          <Text>Bundled by lobbyists: {money(bundled)}</Text>
          <Text size="sm" c="dimmed">
            Contributions registered lobbyists and their PACs gathered and passed on to the
            committee, as it reported them. Already counted in individual contributions, so added
            to no total here.
          </Text>
        </Stack>
      ) : null}
    </Stack>
  );
}

/**
 * The ballot measures a state's committee is on in the cycle, each with its side and linked to its
 * page (state foundation spec §7); nothing for a committee on none.
 */
function BallotMeasures({
  jurisdiction,
  cycle,
  measures,
}: {
  jurisdiction: string;
  cycle: number;
  measures: CommitteeBallotMeasure[];
}) {
  if (measures.length === 0) return null;
  return (
    <section aria-labelledby="ballot-measures">
      <Title order={3} id="ballot-measures" mb="sm">
        Ballot measures
      </Title>
      <Stack gap="xs">
        {measures.map((measure) => (
          <Group key={measure.measure_id} gap="xs" wrap="nowrap" align="baseline">
            <SideBadge side={measure.side} />
            <Anchor component={Link} to={measurePath(jurisdiction, cycle, measure.number)}>
              {measureName(measure)}
            </Anchor>
          </Group>
        ))}
        {measures.length > 1 && (
          <Text c="dimmed" size="sm">
            The committee&apos;s money is counted whole on each measure&apos;s page: its receipts do
            not say which one they are for.
          </Text>
        )}
      </Stack>
    </section>
  );
}

/** Whether a figure is any money: neither 0 nor null, a kind a state has not loaded. */
const isMoney = (amount: number | null) => (amount ?? 0) !== 0;

/** `/committee/:id`: a committee's money in every cycle; whom it gave to and got from in one. */
function CommitteePage() {
  const id = useParams().id ?? "";
  // Keyed, so a table's sort starts over on another committee.
  return <CommitteeView key={id} id={id} />;
}

function CommitteeView({ id }: { id: string }) {
  const committee = $api.useQuery("get", "/v1/committees/{committee_id}", {
    params: { path: { committee_id: id } },
  });
  usePageTitle(committee.data ? (committee.data.name ?? id) : "Committee");

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={committee}
        notFound={
          <Stack>
            <Title order={1}>No committee {id}</Title>
            <Anchor component={Link} to="/">
              Back to fundlens
            </Anchor>
          </Stack>
        }
      >
        {(data) => <CommitteeDetail committee={data} />}
      </QueryStatus>
    </Stack>
  );
}

function CommitteeDetail({ committee }: { committee: Committee }) {
  useScrollToHash();
  const cycles = committee.cycles.map((row) => row.cycle);
  const [cycle, showCycle] = useShownCycle(cycles);
  const shown = committee.cycles.find((row) => row.cycle === cycle);
  const { jurisdiction } = committee;
  const federal = jurisdiction === FEDERAL;
  const kind = [
    // The FEC's own name says whose a federal committee is.
    federal ? null : stateName(jurisdiction),
    committeeType(committee.type),
    committeeDesignation(committee.designation),
  ];
  // Most committees take nothing from organizations; theirs is a column of zeros left out.
  const fromOrganizations = committee.cycles.some((row) => isMoney(row.total_from_organizations));
  // A committee that returned nothing has totals equal to FEC's gross figure; nothing to explain.
  const refunds = committee.cycles.some((row) => row.total_refunds !== 0);
  // Only a hybrid PAC has a non-contribution account; every other committee's is 0.
  const nonContributionAccount = committee.cycles.some((row) =>
    isMoney(row.total_non_contribution_account),
  );
  // Most committees spend nothing independently of a campaign; a super PAC mostly does that.
  const independentExpenditures = committee.cycles.some((row) => isMoney(row.ie_total));
  // Memoized, so the chart's option is not rebuilt on every render.
  const totals = useMemo(
    () => cycleTotals(fromOrganizations, refunds, nonContributionAccount, independentExpenditures),
    [fromOrganizations, refunds, nonContributionAccount, independentExpenditures],
  );
  // Of a state's committee only the kinds of money the state has loaded (spec §3.4).
  const columns = federal ? totals.columns : columnsWithFigures(totals.columns, committee.cycles);

  return (
    <Stack gap="xl">
      <Stack gap={4}>
        <Group gap="sm">
          <Title order={1}>{committee.name ?? committee.committee_id}</Title>
          {committee.party && (
            <Badge size="lg" variant="light" color={partyColour(committee.party)}>
              {committee.party}
            </Badge>
          )}
          {committee.is_conduit && <Badge size="lg">Conduit</Badge>}
        </Group>
        <Text c="dimmed">
          {[...kind, regulatorId(jurisdiction, committee.committee_id)].filter(Boolean).join(" · ")}
        </Text>
        {committee.connected_org && (
          <Text c="dimmed">Connected organization: {committee.connected_org}</Text>
        )}
        {committee.is_conduit && (
          <Text>
            A conduit forwards earmarked contributions to the committees they were meant for.
            fundlens counts each earmark once, at its recipient, so a conduit receives nothing
            here.
          </Text>
        )}
      </Stack>
      {shown && <CycleCoverageNote jurisdiction={jurisdiction} cycle={shown.cycle} />}
      <section aria-labelledby="by-cycle">
        <Title order={2} id="by-cycle" mb="sm">
          Totals by cycle
        </Title>
        {committee.cycles.length === 0 ? (
          <Text c="dimmed">No money is recorded for this committee in any cycle.</Text>
        ) : (
          <Stack gap="md">
            <CycleTotalsChart rows={committee.cycles} series={totals.series} />
            <DataTable
              columns={columns}
              rows={committee.cycles}
              rowKey={(row) => String(row.cycle)}
              rowProps={(row) => ({ id: `cycle-${row.cycle}` })}
            />
            {refunds && (
              <Text c="dimmed" size="sm">
                Refunds: what the committee refunded to givers, already taken out of{" "}
                {fromOrganizations
                  ? "“From individuals” and “From organizations”"
                  : "“From individuals”"}
                .
                {/* The cycle picked below; one whose refunds are 0 has a gross figure equal to
                    its net one, so nothing to add. A state's regulator gives none to compare. */}
                {federal && shown && shown.total_refunds !== 0 && (
                  <>
                    {" "}
                    FEC&apos;s itemized figure counts receipts before refunds: on that basis the
                    committee received {money(gross(shown))} from individuals and organizations in{" "}
                    {shown.cycle}.
                  </>
                )}
              </Text>
            )}
            {nonContributionAccount && (
              <Text c="dimmed" size="sm">
                Non-contribution account: what individuals and organizations give a hybrid PAC
                outside its contribution account, without limit, and counted in no other column.
              </Text>
            )}
            {independentExpenditures && (
              <Text c="dimmed" size="sm">
                Independent expenditures: what the committee spent for or against candidates
                without coordinating with them, for and against together. It is never a
                contribution to them.
              </Text>
            )}
          </Stack>
        )}
      </section>
      {shown && (
        <section aria-labelledby="in-cycle">
          <Stack gap="lg">
            <CycleHeading cycles={cycles} cycle={shown.cycle} onChange={showCycle} />
            <CycleRole shown={shown} />
            <BallotMeasures
              jurisdiction={jurisdiction}
              cycle={shown.cycle}
              // An answer cached from before the API had the field lacks it, for up to a week.
              measures={shown.ballot_measures ?? []}
            />
            <ReportedPanel
              jurisdiction={jurisdiction}
              cycle={shown.cycle}
              reported={shown.reported}
              itemizedTotal={shown.itemized_total}
              coverage={shown.coverage}
              filer="committee"
              missing={
                `${regulator(jurisdiction).label}'s files have no reported totals for this ` +
                `committee in ${shown.cycle}.`
              }
              noCoverage={committee.is_conduit ? CONDUIT_COVERAGE : undefined}
            />
            {shown.total_to_candidates !== null && (
              <section aria-labelledby="top-recipients">
                <Title order={3} id="top-recipients" mb="sm">
                  Top recipients
                </Title>
                <DataTable
                  // Keyed, so the sort starts over in another cycle.
                  key={shown.cycle}
                  columns={RECIPIENT_COLUMNS}
                  rows={shown.top_recipients}
                  rowKey={(row) => `${row.recipient_kind}-${row.recipient_id}`}
                  emptyMessage={`No contributions to candidates or committees in ${shown.cycle}.`}
                />
              </section>
            )}
            <TopDonors
              jurisdiction={jurisdiction}
              cycle={shown.cycle}
              order={3}
              rows={shown.top_donors}
              emptyMessage={`No resolved individual donors in ${shown.cycle}.`}
            />
            {shown.top_organizations.length > 0 && (
              <section aria-labelledby="top-organizations">
                <Title order={3} id="top-organizations">
                  Top organizations
                </Title>
                <Text c="dimmed" size="sm" mb="sm">
                  Grouped by reported name; not resolved like individual donors.{" "}
                  <Anchor component={Link} to="/methodology">
                    Methodology
                  </Anchor>
                </Text>
                <DataTable
                  key={shown.cycle}
                  columns={ORGANIZATION_COLUMNS}
                  rows={shown.top_organizations}
                  rowKey={(organization) => organization.organization_key}
                />
              </section>
            )}
            {shown.loans.length > 0 && (
              <section aria-labelledby="loans">
                <Title order={3} id="loans">
                  Loans
                </Title>
                <Text c="dimmed" size="sm" mb="sm">
                  Each loan at the balance its latest report lists. A loan is never added to the
                  receipts above.
                </Text>
                <LoansTable key={shown.cycle} loans={shown.loans} />
              </section>
            )}
            {shown.debts.length > 0 && (
              <section aria-labelledby="debts">
                <Title order={3} id="debts">
                  Debts
                </Title>
                <Text c="dimmed" size="sm" mb="sm">
                  What the committee owes and to whom, each at the balance its latest report lists,
                  as filed. A debt is in no total on this page.
                </Text>
                <DebtsTable key={shown.cycle} debts={shown.debts} />
              </section>
            )}
            {/* The tab is shown by the cycle's net ie_total, which the page already has: a cycle
                whose expenditures net to exactly $0, a correction cancelling a filing, has none. */}
            {!isMoney(shown.ie_total) ? (
              <section aria-labelledby="contributions">
                <Title order={3} id="contributions" mb="sm">
                  Contributions received
                </Title>
                <CommitteeContributions id={committee.committee_id} cycle={shown.cycle} />
              </section>
            ) : (
              <section aria-labelledby="itemized">
                <Title order={3} id="itemized" mb="sm">
                  Itemized
                </Title>
                {/* Not kept mounted: a tab asks the API for its rows only once opened. */}
                <Tabs defaultValue="contributions" keepMounted={false}>
                  <Tabs.List>
                    <Tabs.Tab value="contributions">Contributions received</Tabs.Tab>
                    <Tabs.Tab value="expenditures">Independent expenditures</Tabs.Tab>
                  </Tabs.List>
                  <Tabs.Panel value="contributions" pt="md">
                    <CommitteeContributions id={committee.committee_id} cycle={shown.cycle} />
                  </Tabs.Panel>
                  <Tabs.Panel value="expenditures" pt="md">
                    <CommitteeIndependentExpenditures id={committee.committee_id} cycle={shown.cycle} />
                  </Tabs.Panel>
                </Tabs>
              </section>
            )}
            {/* Keyed, so its order and category filter start over in another cycle. */}
            <CommitteeSpending
              key={shown.cycle}
              id={committee.committee_id}
              jurisdiction={jurisdiction}
              shown={shown}
            />
          </Stack>
        </section>
      )}
    </Stack>
  );
}

function CommitteeContributions({ id, cycle }: { id: string; cycle: number }) {
  const contributions = $api.useInfiniteQuery(
    "get",
    "/v1/committees/{committee_id}/contributions",
    { params: { path: { committee_id: id }, query: { cycle } } },
    CONTRIBUTION_PAGES,
  );
  return (
    <ContributionsTable
      query={contributions}
      emptyMessage={`No itemized contributions to this committee in ${cycle}.`}
    />
  );
}

function CommitteeIndependentExpenditures({ id, cycle }: { id: string; cycle: number }) {
  const expenditures = $api.useInfiniteQuery(
    "get",
    "/v1/committees/{committee_id}/independent-expenditures",
    { params: { path: { committee_id: id }, query: { cycle } } },
    INDEPENDENT_EXPENDITURE_PAGES,
  );
  return (
    <IndependentExpendituresTable
      query={expenditures}
      emptyMessage={`No independent expenditures by this committee in ${cycle}.`}
    />
  );
}

export default CommitteePage;
