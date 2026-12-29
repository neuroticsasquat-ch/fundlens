import { Stack, Table, Text } from "@mantine/core";
import type { JoinCheck } from "../domain/joinChecks";
import { jurisdictionName } from "../domain/jurisdictions";
import { count, percent } from "./format";

/** Each state's precision beside the size of its sample, and how it was measured (ADR-0017). */
function JoinChecks({ checks }: { checks: JoinCheck[] }) {
  if (checks.length === 0) return null;
  return (
    <Stack gap="sm">
      <Table withTableBorder>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>State</Table.Th>
            <Table.Th>Precision</Table.Th>
            <Table.Th>Joined pairs checked</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {checks.map(({ state, precision, pairs }) => (
            <Table.Tr key={state}>
              <Table.Td>{jurisdictionName(state)}</Table.Td>
              <Table.Td>{percent(precision)}</Table.Td>
              <Table.Td>{count(pairs)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Text size="sm" c="dimmed">
        A state&apos;s gifts have no FEC ids, so DIME cannot score them. Instead, a sample of the
        joins between a state&apos;s givers and federal donors, weighted to common names and large
        totals, was labelled by two language models separately, and a third settled the pairs they
        did not agree on. No person checked the labels. Precision is the share of the sampled joins that
        are one person. A state&apos;s donors are published only at 95% or more.
      </Text>
    </Stack>
  );
}

export default JoinChecks;
