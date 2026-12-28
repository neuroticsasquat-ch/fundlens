import { Anchor, Stack, Title } from "@mantine/core";
import { Link, Navigate, useParams, useSearchParams } from "react-router";
import { $api } from "../api/client";
import type { Office, Race } from "../api/client";
import { isProblem } from "../api/query";
import QueryStatus from "../components/QueryStatus";
import { usePageTitle } from "../components/usePageTitle";
import { FEDERAL } from "../domain/jurisdictions";
import { officeLabel, raceLabel } from "../domain/states";
import { parseCycle } from "../shell/cycleTarget";
import { CANDIDATE_COLUMNS } from "./candidateColumns";
import NotFound from "./NotFound";
import RaceDetail from "./RaceDetail";

/** The URL's office segment, as the API takes it, and its FEC office code. */
const OFFICES = { president: "P", senate: "S", house: "H" } as const satisfies Record<
  string,
  Office
>;

type OfficeSegment = keyof typeof OFFICES;

const isOfficeSegment = (office: string | undefined): office is OfficeSegment =>
  office !== undefined && Object.hasOwn(OFFICES, office);

// The API's pattern for a race's place: `MD`, `MD-05`, `US`. Anything else is no race at all.
const PLACE = /^[A-Z]{2}(-[0-9]{2})?$/;

/** "2024 Senate · Maryland", "2024 House · Maryland 5th", "2024 President". */
function raceHeading(race: Pick<Race, "cycle" | "office" | "state" | "district">): string {
  const office = `${race.cycle} ${officeLabel(race.office)}`;
  // The special badge says "special"; the heading names the seat.
  return race.office === "P" ? office : `${office} · ${raceLabel({ ...race, is_special: false })}`;
}

/** `/race/:cycle/:office/:place` (`?special=1` for the special race): one race and its money. */
function RacePage() {
  const params = useParams();
  const [search] = useSearchParams();
  const cycle = parseCycle(params.cycle);
  const { office, place } = params;
  if (cycle === undefined || !isOfficeSegment(office) || !place || !PLACE.test(place)) {
    return <NotFound />;
  }
  const special = search.get("special") === "1";
  // Keyed, so a table's sort starts over in another race.
  return (
    <RaceView
      key={`${cycle}/${office}/${place}/${special}`}
      cycle={cycle}
      office={office}
      place={place}
      special={special}
    />
  );
}

function RaceView({
  cycle,
  office,
  place,
  special,
}: {
  cycle: number;
  office: OfficeSegment;
  place: string;
  special: boolean;
}) {
  const race = $api.useQuery("get", "/v1/races/{cycle}/{office}/{place}", {
    params: { path: { cycle, office, place }, query: special ? { special: true } : undefined },
  });
  // A seat whose only race in the cycle is a special (1994 Oklahoma, 2018 Alabama) has no regular
  // race, yet the cycle switcher and a seat's other links name the regular one: when it is a 404,
  // look for the special and go there instead.
  const noRegular =
    !special && race.isError && isProblem(race.error) && race.error.status === 404;
  const specialRace = $api.useQuery(
    "get",
    "/v1/races/{cycle}/{office}/{place}",
    { params: { path: { cycle, office, place }, query: { special: true } } },
    { enabled: noRegular },
  );
  const label = officeLabel(OFFICES[office]);
  usePageTitle(race.data ? raceHeading(race.data) : `${cycle} ${label} race`);

  if (noRegular && !specialRace.isError) {
    return (
      <QueryStatus query={specialRace}>
        {() => <Navigate replace to={{ search: "?special=1" }} />}
      </QueryStatus>
    );
  }

  return (
    <Stack gap="lg" py="md">
      <QueryStatus
        query={race}
        notFound={
          <Stack>
            <Title order={1}>
              No {label} {special ? "special " : ""}race for {place} in {cycle}
            </Title>
            <Anchor component={Link} to={`/cycles/${cycle}`}>
              All {cycle} races
            </Anchor>
          </Stack>
        }
      >
        {(data) => (
          <RaceDetail
            race={data}
            jurisdiction={FEDERAL}
            heading={raceHeading(data)}
            columns={CANDIDATE_COLUMNS}
            cyclePath={`/cycles/${cycle}`}
          />
        )}
      </QueryStatus>
    </Stack>
  );
}

export default RacePage;
