import { Badge } from "@mantine/core";
import { DASH } from "./format";

const FOR = { label: "For", color: "teal" };
const AGAINST = { label: "Against", color: "orange" };

// The FEC's codes, and a ballot measure's sides.
const SIDES = { S: FOR, O: AGAINST, support: FOR, oppose: AGAINST } as const;

/**
 * Whether outside spending was for a candidate or against them, or a committee for a ballot measure
 * or against it, as a badge; a dash where it names neither, as an electioneering communication and
 * some 24/48-hour rows do.
 */
function SideBadge({ side }: { side: keyof typeof SIDES | null }) {
  if (side === null) return DASH;
  return (
    // Beside a long name on a phone it keeps its width, or it would read "F…".
    <Badge variant="light" color={SIDES[side].color} flex="none">
      {SIDES[side].label}
    </Badge>
  );
}

export default SideBadge;
