import type { Location, Params, To } from "react-router";
import { useLocation, useMatches } from "react-router";
import { $api } from "../api/client";
import { stateAt, useStates } from "../api/states";

/**
 * What a route tells the cycle switcher (spec NEU-2043 §4.2), as its `handle`. A route without
 * one shows the current cycle and switches to the chosen cycle's race index.
 */
export type CycleHandle = {
  /** The route's cycle, shown in the switcher; undefined when the URL has none. */
  cycle?: (params: Params) => number | undefined;
  /** Where picking `cycle` goes from this route. */
  cycleTarget?: (cycle: number, params: Params, location: Location) => To;
};

export const defaultCycleTarget = (cycle: number): To => `/cycles/${cycle}`;

/** A `:cycle` URL segment as a cycle, or undefined when it is not an integer. */
export function parseCycle(value: string | undefined): number | undefined {
  const cycle = Number(value);
  return value && Number.isInteger(cycle) ? cycle : undefined;
}

/**
 * The cycles to pick from, newest first and undefined until they load, the deepest matched route's
 * cycle, and where picking another should go from it. Under a state's own path the cycles are the
 * state's; where its `:state` names no live state, the page is not found and picks as such.
 */
export function useCycleTarget(): {
  cycles: number[] | undefined;
  cycle: number | undefined;
  target: (cycle: number) => To;
} {
  const matches = useMatches();
  const location = useLocation();
  const federal = $api.useQuery("get", "/v1/cycles");
  const states = useStates();
  const match = [...matches].reverse().find((m) => m.handle != null);
  const params = match?.params ?? {};
  const state = stateAt(states.data, params.state);
  const isPage = params.state === undefined || state !== undefined;
  const handle = (isPage ? (match?.handle ?? {}) : {}) as CycleHandle;
  const federalCycles = federal.data?.map(({ cycle }) => cycle);
  return {
    // Not the federal ones while the answer may yet be a state's.
    cycles: !isPage && states.isPending ? undefined : (state?.cycles ?? federalCycles),
    cycle: handle.cycle?.(params),
    target: (cycle) => (handle.cycleTarget ?? defaultCycleTarget)(cycle, params, location),
  };
}
