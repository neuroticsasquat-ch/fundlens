import { Anchor, Card, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Cycle } from "../api/client";
import StatTile from "../components/StatTile";
import { count, isoDate, money, moneyCompact } from "../components/format";

/**
 * The newest cycle at a glance, on the federal home page or a state's: its totals, a card for each
 * office linking to its races, and the earlier cycles. `path` is a cycle's page, `asOf` the date
 * its data is from; `children` go between the totals and the offices.
 */
function CycleGlance({
  current,
  earlier,
  asOf,
  path,
  offices,
  children,
}: {
  current: Cycle;
  earlier: number[];
  asOf?: string | null;
  path: (cycle: number) => string;
  offices: { anchor: string; name: string }[];
  children?: ReactNode;
}) {
  const page = path(current.cycle);
  return (
    <Stack gap="lg">
      <Stack gap="xs">
        <Text size="sm" c="dimmed">
          {current.cycle} cycle
          {asOf && ` · data as of ${isoDate(asOf)}`}
        </Text>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          <StatTile label="Races" value={count(current.race_count)} to={page} />
          <StatTile
            label="Contributions counted"
            value={count(current.contribution_count)}
            to={page}
          />
          <StatTile
            label="Raised"
            value={moneyCompact(current.total_amount)}
            title={money(current.total_amount)}
            to={page}
          />
        </SimpleGrid>
      </Stack>
      {children}
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        {offices.map(({ anchor, name }) => (
          <Card
            key={anchor}
            component={Link}
            to={`${page}#${anchor}`}
            withBorder
            style={{ color: "inherit", textDecoration: "none" }}
          >
            <Title order={3}>{name}</Title>
            <Text size="sm" c="dimmed">
              Every {name} race in {current.cycle}
            </Text>
          </Card>
        ))}
      </SimpleGrid>
      {earlier.length > 0 && (
        <Group gap="xs">
          <Text size="sm">Earlier cycles:</Text>
          {earlier.map((cycle) => (
            <Anchor key={cycle} component={Link} to={path(cycle)} size="sm">
              {cycle}
            </Anchor>
          ))}
        </Group>
      )}
    </Stack>
  );
}

export default CycleGlance;
