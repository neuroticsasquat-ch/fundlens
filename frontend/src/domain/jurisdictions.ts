import type { CoverageKind } from "../api/client";
import { stateName } from "./states";

/** The federal jurisdiction's code; every other is a state's (`MA`). */
export const FEDERAL = "US";

/** A jurisdiction's name, as a table or a chart gives it: "Federal", "Massachusetts". */
export const jurisdictionName = (code: string) => (code === FEDERAL ? "Federal" : stateName(code));

/** Whose files a jurisdiction's ids and figures are from. */
export type Regulator = {
  /** Before an id or in a possessive: "FEC S4MD00103", "OCPF's files". */
  label: string;
  /** In a sentence: "reported to the FEC", "reported to OCPF". */
  inText: string;
  /** In full, for a page that introduces it. */
  name: string;
};

const REGULATORS: Record<string, Regulator> = {
  [FEDERAL]: { label: "FEC", inText: "the FEC", name: "the Federal Election Commission (FEC)" },
  MA: {
    label: "OCPF",
    inText: "OCPF",
    name: "the Massachusetts Office of Campaign and Political Finance (OCPF)",
  },
};

/** A jurisdiction's regulator; a state not named here yet is called by its own name. */
export function regulator(jurisdiction: string): Regulator {
  const state = stateName(jurisdiction);
  return (
    REGULATORS[jurisdiction] ?? {
      label: state,
      inText: `${state}'s regulator`,
      name: `${state}'s campaign finance regulator`,
    }
  );
}

/** An id as its regulator writes it: "OCPF 90001" for `MA-90001`, "FEC S4MD00103" as it is. */
export function regulatorId(jurisdiction: string, id: string): string {
  const prefix = `${jurisdiction}-`;
  const own = id.startsWith(prefix) ? id.slice(prefix.length) : id;
  return `${regulator(jurisdiction).label} ${own}`;
}

/** Where a state's pages are: `/ma`, or one cycle's, `/ma/2024`. */
export function statePath(code: string, cycle?: number): string {
  const home = `/${code.toLowerCase()}`;
  return cycle === undefined ? home : `${home}/${cycle}`;
}

/** What a state can have loaded, as a coverage note names it. */
export const COVERAGE_LABELS: Record<CoverageKind, string> = {
  donor: "donors",
  contribution: "contributions from individuals",
  committee_transfer: "money between committees",
  organization_receipt: "money from organizations",
  ballot_measure: "ballot measures",
  operating_expenditure: "operating expenditures",
  independent_expenditure: "independent expenditures",
  electioneering_communication: "electioneering communications",
};
