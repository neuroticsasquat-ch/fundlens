import { Anchor } from "@mantine/core";
import { Link } from "react-router";
import { useStates } from "../api/states";
import { statePath } from "../domain/jurisdictions";

/** A link to each live state's pages; nothing until one is published. */
function StateLinks({ onClick }: { onClick?: () => void }) {
  const states = useStates();
  return states.data?.map(({ code, name }) => (
    <Anchor key={code} component={Link} to={statePath(code)} onClick={onClick}>
      {name}
    </Anchor>
  ));
}

export default StateLinks;
