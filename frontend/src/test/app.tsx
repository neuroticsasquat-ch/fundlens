import { render } from "@testing-library/react";
import type { RenderResult } from "@testing-library/react";
import { QueryClient } from "@tanstack/react-query";
import type { HttpHandler } from "msw";
import type { ReactElement, ReactNode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";
import Providers from "../Providers";
import { routes } from "../routes";
import { http, server } from "./api";
import {
  CANDIDATE_OKAFOR,
  COMMITTEES,
  CONTRIBUTIONS,
  CYCLES,
  DATASET,
  DONOR_IDS,
  DONOR_MARLOWE,
  EXPENDITURES,
  MARLOWE_CONTRIBUTIONS,
  META,
  OPERATING_EXPENDITURES,
  PAYEE_BLUE_HARBOR,
  PAYEE_LOOKUP_MORRISON,
  problem,
  RACE_PAGES,
  RACES,
  SEARCH_CALLOWAY,
  SEARCH_HARBOR,
} from "./fixtures";

/**
 * The fixture API: no state live (`massachusettsApi` has one), the 2024 cycle, its races and their pages, OKAFOR's candidate page, three
 * committees' pages, their 2024 contributions, independent expenditures and operating
 * expenditures on one page each, MARLOWE's donor page and his contributions on one page (the id a
 * merge retired redirecting to his), BLUE HARBOR STRATEGIES's payee page, two dataset snapshots,
 * hits for any query containing "calloway" or "harbor", and MORRISON AVERY's lookup for any
 * containing "morrison".
 */
export const fixtureApi = (): HttpHandler[] => [
  http.get("/v1/cycles", ({ response }) => response(200).json(CYCLES)),
  http.get("/v1/states", ({ response }) => response(200).json([])),
  http.get("/v1/meta", ({ response }) => response(200).json(META)),
  http.get("/v1/dataset", ({ response }) => response(200).json(DATASET)),
  http.get("/v1/cycles/{cycle}/races", ({ params, response }) =>
    params.cycle === "2024"
      ? response(200).json(RACES)
      : response(404).json(problem(404, "Not Found", `No cycle ${params.cycle}.`)),
  ),
  http.get("/v1/races/{cycle}/{office}/{place}", ({ params, request, response }) => {
    const special = new URL(request.url).searchParams.get("special") === "true";
    const slug = `${params.cycle}/${params.office}/${params.place}${special ? "-special" : ""}`;
    const race = RACE_PAGES[slug];
    return race
      ? response(200).json(race)
      : response(404).json(problem(404, "Not Found", `No race ${slug}.`));
  }),
  http.get("/v1/candidates/{candidate_id}", ({ params, response }) =>
    params.candidate_id === CANDIDATE_OKAFOR.candidate_id
      ? response(200).json(CANDIDATE_OKAFOR)
      : response(404).json(problem(404, "Not Found", `No candidate ${params.candidate_id}.`)),
  ),
  http.get("/v1/candidates/{candidate_id}/contributions", ({ params, response }) =>
    response(200).json({
      contributions: CONTRIBUTIONS.filter((row) => row.candidate_id === params.candidate_id),
      next_cursor: null,
    }),
  ),
  http.get("/v1/committees/{committee_id}", ({ params, response }) => {
    const committee = COMMITTEES.find((c) => c.committee_id === params.committee_id);
    return committee
      ? response(200).json(committee)
      : response(404).json(problem(404, "Not Found", `No committee ${params.committee_id}.`));
  }),
  http.get("/v1/committees/{committee_id}/contributions", ({ params, response }) =>
    response(200).json({
      contributions: CONTRIBUTIONS.filter(
        (row) => row.recipient_committee_id === params.committee_id,
      ),
      next_cursor: null,
    }),
  ),
  http.get("/v1/committees/{committee_id}/independent-expenditures", ({ params, response }) =>
    response(200).json({
      expenditures: EXPENDITURES.filter((row) => row.committee_id === params.committee_id),
      next_cursor: null,
    }),
  ),
  // `category` keeps a category's payments, sub-items and all; `sort=amount` puts the largest
  // first.
  http.get("/v1/committees/{committee_id}/expenditures", ({ params, request, response }) => {
    const search = new URL(request.url).searchParams;
    const category = search.get("category");
    const rows = OPERATING_EXPENDITURES.filter(
      (row) =>
        row.committee_id === params.committee_id &&
        (category === null || row.spending_category === category),
    );
    if (search.get("sort") === "amount") rows.sort((a, b) => (b.amount ?? 0) - (a.amount ?? 0));
    return response(200).json({ expenditures: rows, next_cursor: null });
  }),
  http.get("/v1/donors/{donor_id}", ({ params, response }) => {
    if (params.donor_id === String(DONOR_IDS.mergedIntoMarlowe))
      return response(301).empty({ headers: { Location: `/v1/donors/${DONOR_IDS.marlowe}` } });
    return params.donor_id === String(DONOR_IDS.marlowe)
      ? response(200).json(DONOR_MARLOWE)
      : response(404).json(problem(404, "Not Found", `No donor ${params.donor_id}.`));
  }),
  http.get("/v1/donors/{donor_id}/contributions", ({ params, request, response }) => {
    const cycle = new URL(request.url).searchParams.get("cycle");
    return response(200).json({
      contributions: MARLOWE_CONTRIBUTIONS.filter(
        (row) =>
          String(row.donor_id) === params.donor_id && (!cycle || String(row.cycle) === cycle),
      ),
      next_cursor: null,
    });
  }),
  // Only its one cycle has payers; any other's list is empty, as the API's is.
  http.get("/v1/payees/{payee_id}", ({ params, request, response }) => {
    if (params.payee_id !== PAYEE_BLUE_HARBOR.payee_id)
      return response(404).json(problem(404, "Not Found", `No payee ${params.payee_id}.`));
    const cycle = Number(
      new URL(request.url).searchParams.get("cycle") ?? PAYEE_BLUE_HARBOR.last_cycle,
    );
    return response(200).json({
      ...PAYEE_BLUE_HARBOR,
      cycle,
      top_payers: cycle === PAYEE_BLUE_HARBOR.cycle ? PAYEE_BLUE_HARBOR.top_payers : [],
    });
  }),
  http.get("/v1/search", ({ request, response }) => {
    const q = new URL(request.url).searchParams.get("q") ?? "";
    const lower = q.toLowerCase();
    if (lower.includes("calloway")) return response(200).json(SEARCH_CALLOWAY);
    return response(200).json(lower.includes("harbor") ? SEARCH_HARBOR : []);
  }),
  http.get("/v1/payee-lookup", ({ request, response }) => {
    const q = new URL(request.url).searchParams.get("q") ?? "";
    return response(200).json(q.toLowerCase().includes("morrison") ? PAYEE_LOOKUP_MORRISON : []);
  }),
];

const testQueryClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });

/**
 * Renders the app at `path` against the fixture API, with `handlers` answering first, and
 * returns the router so a test can assert where it went.
 */
export function renderApp(path: string, { handlers = [] }: { handlers?: HttpHandler[] } = {}) {
  server.use(...handlers, ...fixtureApi());
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const result = render(
    <Providers queryClient={testQueryClient()} env="test">
      <RouterProvider router={router} />
    </Providers>,
  );
  return { router, ...result };
}

/** Renders a component under the app's providers, for one tested outside any page. */
export function renderWithProviders(ui: ReactElement): RenderResult {
  const queryClient = testQueryClient();
  // A wrapper, not part of `ui`, so `rerender` keeps the providers.
  const wrapper = ({ children }: { children: ReactNode }) => (
    <Providers queryClient={queryClient} env="test">
      {children}
    </Providers>
  );
  return render(ui, { wrapper });
}
