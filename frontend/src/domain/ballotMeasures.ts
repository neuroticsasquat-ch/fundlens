import { statePath } from "./jurisdictions";

/** The two sides of a ballot measure, in the order a page gives them, as a heading names each. */
export const SIDES = [
  { side: "support", word: "for" },
  { side: "oppose", word: "against" },
] as const;

/** A measure as the ballot numbers it: "Question 2: Minimum Wage for Tipped Workers". */
export const measureName = ({ number, title }: { number: number; title: string }) =>
  `Question ${number}: ${title}`;

/** A measure's page: `/ma/2024/question/2`, the path search gives it too (`gold.search_entity`). */
export const measurePath = (state: string, cycle: number, number: number) =>
  `${statePath(state, cycle)}/question/${number}`;
