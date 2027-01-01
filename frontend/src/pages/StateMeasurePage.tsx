import { Anchor, Badge, Button, Group, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useState } from "react";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router";
import { $api } from "../api/client";
import type {
  BallotMeasure,
  BallotMeasureCommittee,
  BallotMeasurePageSide,
  BallotMeasureTopDonor,
  State,
} from "../api/client";
import { useDonorsLoaded } from "../api/states";
import { columnsWithFigures } from "../components/columns";
import { CycleCoverageNote } from "../components/CoverageNote";
import DataTable from "../components/DataTable";
import type { Column } from "../components/DataTable";
import QueryStatus from "../components/QueryStatus";
import SideBadge from "../components/SideBadge";
import { count, isoDate, money, reportedMoney } from "../components/format";
import { usePageTitle } from "../components/usePageTitle";
import { measureName, SIDES } from "../domain/ballotMeasures";
import { donorName } from "../domain/donors";
import { regulator, regulatorId, statePath } from "../domain/jurisdictions";
import { parseCycle } from "../shell/cycleTarget";
import NotFound from "./NotFound";
import StateRoute from "./StateRoute";

const NUMBER = /^[1-9]\d{0,3}$/;

// A side can list 100 donors, which on a phone stand above the other side's.
const DONORS_SHOWN = 10;

/** `/ma/:cycle/question/:number`: a ballot measure, the money on each side and whose it is. */
function StateMeasurePage() {
  const { number = "", ...params } = useParams();
  const cycle = parseCycle(params.cycle);
  if (cycle === undefined || !NUMBER.test(number)) return <NotFound />;
  return (
    <StateRoute>
      {(state) => (
        // Keyed, so a list shown whole is short again on another measure.
        <StateMeasureView
          key={`${state.code}/${cycle}/${number}`}
          state={state}
          cycle={cycle}
          number={Number(number)}
        />
      )}
    </StateRoute>
  );
}

function StateMeasureView({
  state,
  cycle,
  number,
}: {
  state: State;
  cycle: number;
  number: number;
}) {
  const measure = $api.useQuery("get", "/v1/states/{state}/measures/{cycle}/{number}", {
    params: { path: { state: state.code, cycle, number } },
  });
  const name = measure.data ? measureName(measure.data) : `Question ${number}`;
  usePageTitle(`${cycle} ${state.name} ${name}`);
  const all = (
    <Anchor component={Link} to={`${statePath(state.code, cycle)}#ballot-measures`}>
      All {cycle} {state.name} ballot measures
    </Anchor>
  );

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={measure}
        notFound={
          <Stack>
            <Title order={1}>
              No {state.name} question {number} in {cycle}
            </Title>
            {all}
          </Stack>
        }
      >
        {(data) => (
          <Stack gap="xl">
            <Stack gap={4}>
              <Title order={1}>{name}</Title>
              <Text c="dimmed">
                {cycle} {state.name} ballot measure
                {data.election_date && ` · election of ${isoDate(data.election_date)}`}
              </Text>
              {all}
            </Stack>
            <CycleCoverageNote jurisdiction={state.code} cycle={cycle} />
            <Money measure={data} />
            <Committees measure={data} />
            <TopDonors measure={data} />
          </Stack>
        )}
      </QueryStatus>
    </Stack>
  );
}

type Figure = {
  name: string;
  value: (side: BallotMeasurePageSide) => number | null;
  format: (amount: number | null) => string;
  /** What the figure is, in a phrase, given the state's regulator's name. */
  note: (regulatorName: string) => string;
};

const FIGURES: Figure[] = [
  {
    name: "Raised",
    value: (side) => side.raised,
    format: reportedMoney,
    note: (regulatorName) =>
      `the receipts the side's committees report to ${regulatorName} for the cycle.`,
  },
  {
    name: "In kind",
    value: (side) => side.in_kind,
    format: money,
    note: () => "goods and services given to those committees, which their receipts leave out.",
  },
  {
    name: "Spent by others",
    value: (side) => side.spending,
    format: money,
    note: () => "what anyone but those committees reported spending for or against the measure.",
  },
];

/** Each side's figures beside the other's. One the state's build holds for neither is left out. */
function Money({ measure }: { measure: BallotMeasure }) {
  const figures = FIGURES.filter(
    ({ name, value }) =>
      name === "Raised" || SIDES.some(({ side }) => value(measure[side]) !== null),
  );
  return (
    <section aria-labelledby="money">
      <Title order={2} id="money" mb="sm">
        Money for and against
      </Title>
      <Table maw={640} mb="sm">
        <Table.Thead>
          <Table.Tr>
            <Table.Td />
            {SIDES.map(({ side }) => (
              <Table.Th key={side} scope="col" ta="right">
                <SideBadge side={side} />
              </Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {figures.map(({ name, value, format }) => (
            <Table.Tr key={name}>
              <Table.Th scope="row">{name}</Table.Th>
              {SIDES.map(({ side }) => (
                <Table.Td key={side} ta="right" style={{ fontVariantNumeric: "tabular-nums" }}>
                  {format(value(measure[side]))}
                </Table.Td>
              ))}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Text c="dimmed" size="sm">
        {figures
          .map(({ name, note }) => `${name}: ${note(regulator(measure.state).inText)}`)
          .join(" ")}{" "}
        None is part of another.
      </Text>
    </section>
  );
}

/** What `children` gives of each side, beside each other, or one over the other on a phone. */
function BothSides({
  title,
  children,
}: {
  title: string;
  children: (side: (typeof SIDES)[number]) => ReactNode;
}) {
  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
      {SIDES.map((each) => {
        const id = `${title.toLowerCase().replaceAll(" ", "-")}-${each.word}`;
        return (
          <section key={each.side} aria-labelledby={id}>
            <Title order={2} size="h3" id={id} mb="sm">
              {title} {each.word}
            </Title>
            {children(each)}
          </section>
        );
      })}
    </SimpleGrid>
  );
}

const committeeColumns = (jurisdiction: string): Column<BallotMeasureCommittee>[] => [
  {
    key: "committee",
    header: "Committee",
    render: ({ committee_id: id, name, is_shared: isShared }) => (
      <Group gap="xs">
        {/* One that has filed nothing in the cycle has no name, and may have no page. */}
        {name === null ? (
          regulatorId(jurisdiction, id)
        ) : (
          <Anchor component={Link} to={`/committee/${id}`} inherit>
            {name}
          </Anchor>
        )}
        {isShared && (
          <Badge variant="light" color="gray">
            Shared
          </Badge>
        )}
      </Group>
    ),
  },
  {
    key: "raised",
    header: "Raised",
    align: "right",
    render: (committee) => reportedMoney(committee.raised),
    sortValue: (committee) => committee.raised,
  },
  {
    key: "in-kind",
    header: "In kind",
    align: "right",
    render: (committee) => money(committee.in_kind),
    sortValue: (committee) => committee.in_kind,
  },
];

function Committees({ measure }: { measure: BallotMeasure }) {
  const every = SIDES.flatMap(({ side }) => measure[side].committees);
  // Over both sides, so that their tables have the same columns; "Raised" is there regardless.
  const withFigures = columnsWithFigures(committeeColumns(measure.state), every);
  const columns = committeeColumns(measure.state).filter(
    ({ key }) => key === "raised" || withFigures.some((column) => column.key === key),
  );
  return (
    <Stack gap="sm">
      <BothSides title="Committees">
        {({ side, word }) => (
          <DataTable
            columns={columns}
            rows={measure[side].committees}
            rowKey={(committee) => committee.committee_id}
            emptyMessage={`No committee is ${word} the measure.`}
            minWidth={0}
          />
        )}
      </BothSides>
      {every.some((committee) => committee.is_shared) && (
        <Text c="dimmed" size="sm">
          Shared: the committee is on another of the cycle&apos;s measures too. Its
          receipts do not say which one they are for, so all its money is counted on each one&apos;s
          page, and was not necessarily spent on this one.
        </Text>
      )}
    </Stack>
  );
}

const KINDS: Record<BallotMeasureTopDonor["kind"], string | null> = {
  donor: null,
  contributor: "Not matched to a donor",
  organization: "Organization",
  committee: "Committee",
};

/** A donor's page or a committee's, where the giver has one. */
function giverPath({ donor_id: donor, committee_id: committee }: BallotMeasureTopDonor) {
  if (donor !== null) return `/donor/${donor}`;
  return committee === null ? null : `/committee/${committee}`;
}

function Giver({ giver }: { giver: BallotMeasureTopDonor }) {
  const path = giverPath(giver);
  const name =
    giver.donor_id === null
      ? (giver.name ?? giver.committee_id)
      : donorName({ donor_id: giver.donor_id, display_name: giver.name });
  const kind = KINDS[giver.kind];
  return (
    <>
      {path === null ? (
        name
      ) : (
        <Anchor component={Link} to={path} inherit>
          {name}
        </Anchor>
      )}
      {kind && (
        <Text size="xs" c="dimmed">
          {kind}
        </Text>
      )}
    </>
  );
}

// In no order but their own: a list is cut short, so sorting it would order only what is shown.
const DONOR_COLUMNS: Column<BallotMeasureTopDonor>[] = [
  { key: "rank", header: "Rank", align: "right", render: (giver) => count(giver.rank) },
  { key: "donor", header: "Donor", render: (giver) => <Giver giver={giver} /> },
  { key: "amount", header: "Amount", align: "right", render: (giver) => money(giver.amount) },
];

/**
 * Who gave each side most: people, organizations and committees in one ranking. Absent, as on
 * every state page, until the cycle's donors are loaded, since the list would have nobody in it.
 */
function TopDonors({ measure }: { measure: BallotMeasure }) {
  const isLoaded = useDonorsLoaded(measure.state, measure.cycle);
  if (!isLoaded) return null;
  const isUnmatched = SIDES.some(({ side }) =>
    measure[side].top_donors.some(({ kind }) => kind === "contributor"),
  );
  return (
    <Stack gap="sm">
      <BothSides title="Top donors">
        {({ side, word }) => (
          <SideDonors
            donors={measure[side].top_donors}
            emptyMessage={
              measure[side].committee_count === 0
                ? `No committee is ${word} the measure, so nobody has given to one.`
                : "No itemized gift to the side's committees."
            }
          />
        )}
      </BothSides>
      <Text c="dimmed" size="sm">
        Who gave most to each side&apos;s committees in the cycle, up to 100 a side, in money and in
        kind together. Organizations
        are grouped by reported name.
        {isUnmatched &&
          " Someone not matched to a donor is listed under the name reported, and may be listed" +
            " more than once."}{" "}
        <Anchor component={Link} to="/methodology">
          Methodology
        </Anchor>
      </Text>
    </Stack>
  );
}

function SideDonors({
  donors,
  emptyMessage,
}: {
  donors: BallotMeasureTopDonor[];
  emptyMessage: string;
}) {
  const [isWhole, setIsWhole] = useState(false);
  return (
    <>
      <DataTable
        columns={DONOR_COLUMNS}
        rows={isWhole ? donors : donors.slice(0, DONORS_SHOWN)}
        rowKey={(giver) => String(giver.rank)}
        emptyMessage={emptyMessage}
        minWidth={0}
      />
      {!isWhole && donors.length > DONORS_SHOWN && (
        <Button variant="subtle" size="compact-sm" mt="xs" onClick={() => setIsWhole(true)}>
          Show all {count(donors.length)}
        </Button>
      )}
    </>
  );
}

export default StateMeasurePage;
