import { Stack, Text, Title } from "@mantine/core";
import { $api } from "../api/client";
import QueryStatus from "../components/QueryStatus";
import { usePageTitle } from "../components/usePageTitle";
import SearchBox from "../search/SearchBox";
import CycleGlance from "./CycleGlance";

const OFFICES = [
  { anchor: "president", name: "President" },
  { anchor: "senate", name: "Senate" },
  { anchor: "house", name: "House" },
];

/** The front door: what fundlens is, a search box, and the current cycle at a glance. */
function HomePage() {
  usePageTitle();
  const cycles = $api.useQuery("get", "/v1/cycles");
  const meta = $api.useQuery("get", "/v1/meta");

  return (
    <Stack gap="xl" py="md">
      <Stack gap="xs">
        <Title order={1}>Who funds federal races.</Title>
        <Text c="dimmed" maw={720}>
          Donor, candidate and committee money for every federal race since 1980, with donors
          resolved across name, employer and address variants.
        </Text>
      </Stack>
      <SearchBox size="lg" autoFocus />
      <QueryStatus query={cycles}>
        {([current, ...earlier]) =>
          current === undefined ? (
            <Text>No cycles are published yet.</Text>
          ) : (
            <CycleGlance
              current={current}
              earlier={earlier.map(({ cycle }) => cycle)}
              asOf={meta.data?.published_at}
              path={(cycle) => `/cycles/${cycle}`}
              offices={OFFICES}
            />
          )
        }
      </QueryStatus>
    </Stack>
  );
}

export default HomePage;
