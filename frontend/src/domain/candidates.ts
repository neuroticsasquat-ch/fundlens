import type { RaceCandidate } from "../api/client";

/**
 * A candidate's money in a race or a cycle: from individuals, from committees, via joint
 * fundraising committees and their own. A kind a state has not loaded is null, and adds nothing.
 */
export const candidateTotal = (
  candidate: Pick<
    RaceCandidate,
    "total_individual" | "total_committee" | "total_jfc_transfers" | "self_funding"
  >,
) =>
  candidate.total_individual +
  (candidate.total_committee ?? 0) +
  (candidate.total_jfc_transfers ?? 0) +
  candidate.self_funding;

/** A candidate's name, or their FEC id when gold has no name for them. */
export const candidateName = (candidate: RaceCandidate) => candidate.name ?? candidate.candidate_id;
