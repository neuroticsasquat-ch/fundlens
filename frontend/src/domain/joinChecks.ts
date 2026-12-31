/** A state's join check (ADR-0017): of the joined pairs sampled, the share that are one person. */
export type JoinCheck = {
  /** The state's code: `MA`. */
  state: string;
  /** Between 0 and 1. */
  precision: number;
  /** The joined pairs in the sample, the figure's sample size. */
  pairs: number;
};

/**
 * The checks passed so far, one a state, as `fundlens validate --jurisdiction` reported them. A
 * state is added with the change that publishes its donors, which also rewrites what the state's
 * section of `content/methodology.md` says of them; until then the page says nothing of a check.
 */
export const JOIN_CHECKS: JoinCheck[] = [{ state: "MA", precision: 0.975, pairs: 200 }];
