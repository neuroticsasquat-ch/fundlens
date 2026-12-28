import type { UseQueryResult } from "@tanstack/react-query";
import { $api } from "./client";
import type { State } from "./client";

/** The states with a live build, each with what it holds; none until the first is published. */
export const useStates = (): UseQueryResult<State[], unknown> =>
  $api.useQuery("get", "/v1/states");

/**
 * The state a URL's first segment names, which is its code in lower case (`/ma`), or undefined
 * where no live state has it.
 */
export const stateAt = (states: State[] | undefined, segment: string | undefined) =>
  states?.find(({ code }) => code.toLowerCase() === segment);
