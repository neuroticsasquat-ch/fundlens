import type { SearchKind, SearchResult } from "../api/client";
import { isStateSlug } from "../domain/states";

/**
 * The SPA route of a race's slug (`2024/senate/NE-special` → `/race/2024/senate/NE?special=1`). A
 * state race's slug is its page's path, `-special` and all.
 */
export function raceRoute(slug: string): string {
  if (isStateSlug(slug)) return `/${slug}`;
  return slug.endsWith("-special")
    ? `/race/${slug.slice(0, -"-special".length)}?special=1`
    : `/race/${slug}`;
}

/**
 * The hits whose page the site has: every one but a ballot measure's, whose page is NEU-3141's. Drop
 * this, and its uses, there.
 */
export const withPages = (results: SearchResult[]): SearchResult[] =>
  results.filter(({ kind }) => kind !== "ballot_measure");

/**
 * The route a search hit opens. A race's `aliases` is its slug, and a ballot measure's
 * its path (`gold.search_entity`).
 */
export function searchTarget(result: SearchResult): string {
  switch (result.kind) {
    case "race":
      return raceRoute(result.aliases ?? "");
    case "candidate":
      return `/candidate/${result.id}`;
    case "committee":
      return `/committee/${result.id}`;
    case "donor":
      return `/donor/${result.id}`;
    case "payee":
      return `/payee/${result.id}`;
    case "ballot_measure":
      return `/${result.aliases ?? ""}`;
  }
}

/** The dimmed second line of a hit: its aliases, except a race's or a measure's, which is a path. */
export function searchAliases(result: SearchResult): string | null {
  return result.kind === "race" || result.kind === "ballot_measure" ? null : result.aliases;
}

export const KIND_LABELS: Record<SearchKind, string> = {
  race: "Races",
  ballot_measure: "Ballot measures",
  candidate: "Candidates",
  committee: "Committees",
  donor: "Donors",
  payee: "Payees",
};

// Display order: the labels' own, so every kind the API returns has a group.
const KIND_ORDER = Object.keys(KIND_LABELS) as SearchKind[];

export type SearchGroup = {
  kind: SearchKind;
  label: string;
  /** Each hit with its position in the API's list, which is best first across every kind. */
  hits: { result: SearchResult; index: number }[];
};

/** Hits grouped by kind in display order, empty groups left out, each in the API's order. */
export function groupByKind(results: SearchResult[]): SearchGroup[] {
  return KIND_ORDER.map((kind) => ({
    kind,
    label: KIND_LABELS[kind],
    hits: results.flatMap((result, index) => (result.kind === kind ? [{ result, index }] : [])),
  })).filter((group) => group.hits.length > 0);
}
