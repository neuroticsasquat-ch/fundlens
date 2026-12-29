import type { UseQueryResult } from "@tanstack/react-query";
import { $api } from "./client";
import type { State, StateCycle } from "./client";
import { FEDERAL } from "../domain/jurisdictions";

/** The states with a live build, each with what it holds; none until the first is published. */
export const useStates = (): UseQueryResult<State[], unknown> =>
  $api.useQuery("get", "/v1/states");

/** What a jurisdiction's build of one cycle holds; asked of a state only, never of the FEC's. */
export const useCycleCoverage = (
  jurisdiction: string,
  cycle: number,
): UseQueryResult<StateCycle, unknown> =>
  $api.useQuery(
    "get",
    "/v1/states/{state}/cycles/{cycle}",
    { params: { path: { state: jurisdiction, cycle } } },
    { enabled: jurisdiction !== FEDERAL },
  );

/** Whether a cycle's coverage says its givers are resolved into donors, as every federal one's are. */
export function useDonorsLoaded(jurisdiction: string, cycle: number): boolean {
  const coverage = useCycleCoverage(jurisdiction, cycle);
  return jurisdiction === FEDERAL || !!coverage.data?.loaded.includes("donor");
}

/**
 * The state a URL's first segment names, which is its code in lower case (`/ma`), or undefined
 * where no live state has it.
 */
export const stateAt = (states: State[] | undefined, segment: string | undefined) =>
  states?.find(({ code }) => code.toLowerCase() === segment);
