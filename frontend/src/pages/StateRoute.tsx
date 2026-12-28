import type { ReactNode } from "react";
import { useParams } from "react-router";
import type { State } from "../api/client";
import { stateAt, useStates } from "../api/states";
import QueryStatus from "../components/QueryStatus";
import NotFound from "./NotFound";

// A state's code in lower case: no other first segment asks the API which states are live.
const SEGMENT = /^[a-z]{2}$/;

/**
 * A page under a state's own path, given the state its first segment names. Any other first
 * segment is no page at all, so a state shadows no address (state foundation spec §3.4).
 */
function StateRoute({ children }: { children: (state: State) => ReactNode }) {
  const { state: segment = "" } = useParams();
  const states = useStates();
  if (!SEGMENT.test(segment)) return <NotFound />;
  return (
    <QueryStatus query={states}>
      {(live) => {
        const state = stateAt(live, segment);
        return state ? children(state) : <NotFound />;
      }}
    </QueryStatus>
  );
}

export default StateRoute;
