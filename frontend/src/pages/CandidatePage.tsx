import { Anchor, Badge, Group, Stack, Text, Title } from "@mantine/core";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type { Candidate, CandidateCycle, LeadershipPac } from "../api/client";
import { CONTRIBUTION_PAGES } from "../api/contributions";
import BundlersTable from "../components/BundlersTable";
import { columnsWithFigures } from "../components/columns";
import ContributionsTable from "../components/ContributionsTable";
import { CycleCoverageNote } from "../components/CoverageNote";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import LoansTable from "../components/LoansTable";
import QueryStatus from "../components/QueryStatus";
import TopDonorsTable from "../components/TopDonorsTable";
import { DASH, money } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { candidateTotal } from "../domain/candidates";
import { FEDERAL, regulator, regulatorId } from "../domain/jurisdictions";
import {
  isOffice,
  officeLabel,
  raceLabel,
  raceSlugLabel,
  stateName,
  stateOfficeLabel,
} from "../domain/states";
import { raceRoute } from "../search/target";
import { partyColour } from "../theme";
import CandidateOutsideSpending from "./CandidateOutsideSpending";
import CycleHeading from "./CycleHeading";
import CycleTotalsChart from "./CycleTotalsChart";
import type { CycleSeries } from "./cycleTotalsOption";
import { useScrollToHash, useShownCycle } from "./entityCycle";
import GiftSizeChart from "./GiftSizeChart";
import ReportedPanel from "./ReportedPanel";

const CYCLE_COLUMNS: Column<CandidateCycle>[] = [
  {
    key: "cycle",
    header: "Cycle",
    render: (row) => row.cycle,
    sortValue: (row) => row.cycle,
  },
  {
    key: "race",
    header: "Race",
    render: (row) =>
      row.race_slug ? (
        <Anchor component={Link} to={raceRoute(row.race_slug)}>
          {raceSlugLabel(row.race_slug)}
        </Anchor>
      ) : (
        DASH
      ),
  },
  {
    key: "individual",
    header: "From individuals",
    align: "right",
    render: (row) => money(row.total_individual),
    sortValue: (row) => row.total_individual,
  },
  {
    key: "committee",
    header: "From committees",
    align: "right",
    render: (row) => money(row.total_committee),
    sortValue: (row) => row.total_committee,
  },
  {
    key: "jfc",
    header: "Via joint fundraising",
    align: "right",
    render: (row) => money(row.total_jfc_transfers),
    sortValue: (row) => row.total_jfc_transfers,
  },
  {
    key: "self",
    header: "Self-funding",
    align: "right",
    render: (row) => money(row.self_funding),
    sortValue: (row) => row.self_funding,
  },
  {
    key: "total",
    header: "Total",
    align: "right",
    render: (row) => money(candidateTotal(row)),
    sortValue: candidateTotal,
  },
  // Independent expenditures, by committees and non-committee spenders, for or against the
  // candidate, never theirs, so after their Total and in no bar of the chart. The cycle's other
  // kinds of outside spending are in its own section.
  {
    key: "ie-support",
    header: "Independent expenditures for",
    align: "right",
    render: (row) => money(row.ie_support),
    sortValue: (row) => row.ie_support,
  },
  {
    key: "ie-oppose",
    header: "Independent expenditures against",
    align: "right",
    render: (row) => money(row.ie_oppose),
    sortValue: (row) => row.ie_oppose,
  },
];

const CYCLE_SERIES: CycleSeries<CandidateCycle>[] = [
  { name: "From individuals", value: (row) => row.total_individual },
  { name: "From committees", value: (row) => row.total_committee },
  { name: "Via joint fundraising", value: (row) => row.total_jfc_transfers },
  { name: "Self-funding", value: (row) => row.self_funding },
];

/**
 * "Senate · Maryland", "House · Maryland 5th", "President"; null when gold has no office. A state's
 * candidate has the state named first, "Massachusetts · House · 3rd Suffolk", their `H` and `S`
 * being its own legislature's. Their district is a code only the race's slug puts a name to, so
 * one who sought an office not up in their newest cycle has the office alone.
 */
function seatLabel(candidate: Candidate): string | null {
  const { jurisdiction, office, state, district } = candidate;
  if (jurisdiction !== FEDERAL) {
    const slug = candidate.cycles[0]?.race_slug;
    const seat = slug ? raceSlugLabel(slug) : office && stateOfficeLabel(office);
    return [stateName(jurisdiction), seat].filter(Boolean).join(" · ");
  }
  if (office === null || !isOffice(office)) return null;
  // Without a state there is no seat to name, only the office.
  if (office === "P" || state === null) return officeLabel(office);
  const seat = raceLabel({ office, state, district: district ?? "00", is_special: false });
  return `${officeLabel(office)} · ${seat}`;
}

// From 2008 a candidate's reported totals are their credited committees' added up; before it FEC's
// own row for the candidate (every-FEC-dollar spec §4.3).
const COMMITTEE_SUMMARIES_FROM = 2008;

/**
 * Why a cycle shows no reported totals: from 2008, no committee is credited to the candidate. The
 * API names no handoff (CONTEXT.md: never inferred), so where the candidate still has individuals'
 * money, as a handoff's first candidate does, the note gives the handoff rule as a possible cause
 * rather than claiming it (spec §4.3).
 */
function missingReported(row: CandidateCycle, jurisdiction: string): string {
  if (
    jurisdiction !== FEDERAL ||
    row.cycle < COMMITTEE_SUMMARIES_FROM ||
    row.itemized_total !== null
  ) {
    return `${regulator(jurisdiction).label}'s files have no reported totals for this candidate in ${row.cycle}.`;
  }
  const credited = `No committee's reported totals are credited to this candidate in ${row.cycle}.`;
  if (row.total_individual === 0) return credited;
  return (
    `${credited} A campaign committee handed to another candidate during the cycle counts whole ` +
    "as the second candidate's, what it raised before the handoff included."
  );
}

/** `cycles`, in any order, as "2024"; "2018–2024" for a run of cycles; "2012, 2018–2024" with a gap. */
function cycleSpans(cycles: number[]): string {
  const spans: [number, number][] = [];
  for (const cycle of [...cycles].sort((a, b) => a - b)) {
    const last = spans.at(-1);
    if (last && cycle === last[1] + 2) last[1] = cycle;
    else spans.push([cycle, cycle]);
  }
  return spans.map(([from, to]) => (from === to ? String(from) : `${from}–${to}`)).join(", ");
}

/**
 * The leadership PACs the candidate sponsors, in any cycle (every-FEC-dollar spec §7.7), each
 * with the cycles it was theirs. A link opens the PAC in the cycle shown here when it was theirs
 * then, else in the latest cycle it was. Across cycles, not the shown one's alone: a retired
 * member's PAC is theirs in cycles they ran in none.
 */
function LeadershipPacs({ pacs, cycle }: { pacs: LeadershipPac[]; cycle: number | undefined }) {
  const many = pacs.length > 1;
  return (
    <Stack gap={0}>
      <Text>
        {many ? "Leadership PACs" : "Leadership PAC"}:{" "}
        {pacs.map((pac, index) => {
          const opened =
            cycle !== undefined && pac.cycles.includes(cycle) ? cycle : Math.max(...pac.cycles);
          return (
            <span key={pac.committee_id}>
              {index > 0 && "; "}
              <Anchor component={Link} to={`/committee/${pac.committee_id}?cycle=${opened}`}>
                {pac.name ?? pac.committee_id}
              </Anchor>{" "}
              ({cycleSpans(pac.cycles)})
            </span>
          );
        })}
      </Text>
      <Text size="sm" c="dimmed">
        {many
          ? "PACs this member sponsors; their money is not counted as the campaign's."
          : "A PAC this member sponsors; its money is not counted as the campaign's."}
      </Text>
    </Stack>
  );
}

/** `/candidate/:id`: a candidate's money in every cycle, and what they received in one. */
function CandidatePage() {
  const id = useParams().id ?? "";
  // Keyed, so a table's sort starts over on another candidate.
  return <CandidateView key={id} id={id} />;
}

function CandidateView({ id }: { id: string }) {
  const candidate = $api.useQuery("get", "/v1/candidates/{candidate_id}", {
    params: { path: { candidate_id: id } },
  });
  usePageTitle(candidate.data ? (candidate.data.name ?? id) : "Candidate");

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={candidate}
        notFound={
          <Stack>
            <Title order={1}>No candidate {id}</Title>
            <Anchor component={Link} to="/">
              Back to fundlens
            </Anchor>
          </Stack>
        }
      >
        {(data) => <CandidateDetail candidate={data} />}
      </QueryStatus>
    </Stack>
  );
}

function CandidateDetail({ candidate }: { candidate: Candidate }) {
  useScrollToHash();
  const cycles = candidate.cycles.map((row) => row.cycle);
  const [cycle, showCycle] = useShownCycle(cycles);
  const shown = candidate.cycles.find((row) => row.cycle === cycle);
  const seat = seatLabel(candidate);
  const federal = candidate.jurisdiction === FEDERAL;
  // Of a state's candidate only the kinds of money the state has loaded (spec §3.4).
  const columns = federal ? CYCLE_COLUMNS : columnsWithFigures(CYCLE_COLUMNS, candidate.cycles);

  return (
    <Stack gap="xl">
      <Stack gap={4}>
        <Group gap="sm">
          <Title order={1}>{candidate.name ?? candidate.candidate_id}</Title>
          {candidate.party && (
            <Badge size="lg" variant="light" color={partyColour(candidate.party)}>
              {candidate.party}
            </Badge>
          )}
        </Group>
        <Text c="dimmed">
          {seat ? `${seat} · ` : ""}
          {regulatorId(candidate.jurisdiction, candidate.candidate_id)}
        </Text>
        {candidate.leadership_pacs.length > 0 && (
          <LeadershipPacs pacs={candidate.leadership_pacs} cycle={cycle} />
        )}
      </Stack>
      {shown && <CycleCoverageNote jurisdiction={candidate.jurisdiction} cycle={shown.cycle} />}
      <section aria-labelledby="by-cycle">
        <Title order={2} id="by-cycle" mb="sm">
          Totals by cycle
        </Title>
        {candidate.cycles.length === 0 ? (
          <Text c="dimmed">No money is recorded for this candidate in any cycle.</Text>
        ) : (
          <Stack gap="md">
            <CycleTotalsChart rows={candidate.cycles} series={CYCLE_SERIES} />
            <DataTable
              columns={columns}
              rows={candidate.cycles}
              rowKey={(row) => String(row.cycle)}
              rowProps={(row) => ({ id: `cycle-${row.cycle}` })}
            />
          </Stack>
        )}
      </section>
      {shown && (
        <section aria-labelledby="in-cycle">
          <Stack gap="lg">
            <CycleHeading cycles={cycles} cycle={shown.cycle} onChange={showCycle} />
            <ReportedPanel
              jurisdiction={candidate.jurisdiction}
              cycle={shown.cycle}
              reported={shown.reported}
              itemizedTotal={shown.itemized_total}
              coverage={shown.coverage}
              filer="campaign"
              missing={missingReported(shown, candidate.jurisdiction)}
              notes={
                shown.reported_includes_converted_committee && (
                  <Text size="sm" c="dimmed">
                    Includes a campaign committee that became a PAC, counted whole with what it
                    raised after converting, which FEC credits to no candidate; so these figures
                    differ from FEC&apos;s for the candidate.
                  </Text>
                )
              }
            />
            {/* Of a state's candidate, whose donors are not resolved, there is only the lump the
                reported totals above already give. */}
            {(federal || shown.gift_sizes.some((size) => size.bucket !== "unitemized")) && (
              <section aria-labelledby="gift-sizes">
                <Title order={3} id="gift-sizes" mb="sm">
                  Gift sizes
                </Title>
                <GiftSizeChart
                  sizes={shown.gift_sizes}
                  cycle={shown.cycle}
                  totalIndividual={shown.total_individual}
                />
              </section>
            )}
            {(federal || shown.top_donors.length > 0) && (
              <section aria-labelledby="top-donors">
                <Title order={3} id="top-donors" mb="sm">
                  Top donors
                </Title>
                <TopDonorsTable
                  // Keyed, so the sort starts over in another cycle.
                  key={shown.cycle}
                  rows={shown.top_donors}
                  emptyMessage={`No resolved individual donors in ${shown.cycle}.`}
                />
              </section>
            )}
            {shown.loans.length > 0 && (
              <section aria-labelledby="loans">
                <Title order={3} id="loans">
                  Loans
                </Title>
                <Text c="dimmed" size="sm" mb="sm">
                  Loans to the candidate&apos;s committees, each at the balance its latest report
                  lists. A loan is never added to the totals above.
                </Text>
                <LoansTable key={shown.cycle} loans={shown.loans} withCommittee />
              </section>
            )}
            {shown.bundlers.length > 0 && (
              <section aria-labelledby="bundlers">
                <Title order={3} id="bundlers">
                  Bundled by lobbyists
                </Title>
                <Text c="dimmed" size="sm" mb="sm">
                  Lobbyists and registrants the candidate&apos;s committees name on Form 3L as
                  having bundled contributions, one row for each report that names them. The
                  gifts are already counted as the individuals&apos;, so these amounts are never
                  added to the totals above.
                </Text>
                <Text size="sm" mb="sm">
                  {shown.bundlers.length} {shown.bundlers.length === 1 ? "line" : "lines"},{" "}
                  {money(shown.bundlers.reduce((sum, bundler) => sum + (bundler.amount ?? 0), 0))}{" "}
                  bundled in all
                </Text>
                <BundlersTable key={shown.cycle} bundlers={shown.bundlers} />
              </section>
            )}
            {/* Others' money, never the candidate's: after what they received, before the long
                list of it. */}
            <CandidateOutsideSpending spending={shown.outside_spending} cycle={shown.cycle} />
            <section aria-labelledby="contributions">
              <Title order={3} id="contributions" mb="sm">
                Contributions
              </Title>
              <CandidateContributions id={candidate.candidate_id} cycle={shown.cycle} />
            </section>
          </Stack>
        </section>
      )}
    </Stack>
  );
}

function CandidateContributions({ id, cycle }: { id: string; cycle: number }) {
  const contributions = $api.useInfiniteQuery(
    "get",
    "/v1/candidates/{candidate_id}/contributions",
    { params: { path: { candidate_id: id }, query: { cycle } } },
    CONTRIBUTION_PAGES,
  );
  return (
    <ContributionsTable
      query={contributions}
      emptyMessage={`No itemized contributions to this candidate in ${cycle}.`}
    />
  );
}

export default CandidatePage;
