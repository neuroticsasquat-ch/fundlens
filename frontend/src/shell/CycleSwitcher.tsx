import { Select } from "@mantine/core";
import { useNavigate } from "react-router";
import { useCycleTarget } from "./cycleTarget";

/** Picks a cycle and goes to the same page for it, where the route says what that is. */
function CycleSwitcher({ onPick }: { onPick?: () => void }) {
  const { cycles, cycle, target } = useCycleTarget();
  const navigate = useNavigate();
  const shown = cycle ?? cycles?.[0];

  return (
    <Select
      aria-label="Cycle"
      w={96}
      data={(cycles ?? []).map(String)}
      value={shown === undefined ? null : String(shown)}
      allowDeselect={false}
      disabled={!cycles}
      onChange={(value) => {
        if (value === null) return;
        navigate(target(Number(value)));
        onPick?.();
      }}
    />
  );
}

export default CycleSwitcher;
