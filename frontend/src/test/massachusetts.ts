import type { HttpHandler } from "msw";
import type {
  BallotMeasure,
  BallotMeasurePageSide,
  BallotMeasureSummary,
  Candidate,
  CandidateCycle,
  Committee,
  CommitteeCycle,
  Contribution,
  Donor,
  OutsideSpending,
  Payee,
  ReportedTotals,
  State,
  StateCycle,
  StateOfficeRaces,
  StateRace,
  StateRaceCandidate,
  StateRaceSummary,
  TopDonor,
} from "../api/client";
import { http } from "./api";
import {
  DONOR_IDS,
  DONOR_MARLOWE,
  MARLOWE_CONTRIBUTIONS,
  PAYEE_BLUE_HARBOR,
  problem,
} from "./fixtures";

// Massachusetts as the API serves it with the invented OCPF files (tests/fixtures/ocpf/) loaded:
// its receipts are, and its spending and outside spending are not, so null. A few races of each
// office are here, not all 210, and a statewide one, which 2024 does not elect, stands in 2022.

export const MASSACHUSETTS: State = {
  code: "MA",
  name: "Massachusetts",
  cycles: [2024, 2022],
  loaded: ["contribution", "committee_transfer", "organization_receipt"],
  not_loaded: [
    "donor",
    "ballot_measure",
    "operating_expenditure",
    "independent_expenditure",
    "electioneering_communication",
  ],
  source_date: "2026-12-25",
};

const { loaded, not_loaded, source_date } = MASSACHUSETTS;

export const MA_CYCLE: StateCycle = {
  state: "MA",
  cycle: 2024,
  race_count: 210,
  contribution_count: 7,
  total_amount: 1735,
  loaded,
  not_loaded,
  source_date,
  ballot_measures: [],
};

const EMPTY_SIDE: BallotMeasurePageSide = {
  raised: 0,
  in_kind: 0,
  spending: 0,
  committee_count: 0,
  committees: [],
  top_donors: [],
};

// On both of the cycle's measures, so its money is whole in each.
const YES_ON_EXAMPLES: BallotMeasurePageSide = {
  raised: 403,
  in_kind: 50,
  spending: 250,
  committee_count: 1,
  committees: [
    { committee_id: "MA-90400", name: "Yes on Examples", raised: 403, in_kind: 50, is_shared: true },
  ],
  top_donors: [
    {
      rank: 1,
      kind: "organization",
      donor_id: null,
      organization_key: "EXAMPLE WIDGETS",
      committee_id: null,
      name: "Example Widgets LLC",
      amount: 450,
    },
  ],
};

/** The measures by number: one with both sides, and one with nobody against it. */
export const MA_MEASURES: Record<string, BallotMeasure> = {
  "1": {
    measure_id: "MA-2024-question-1",
    state: "MA",
    cycle: 2024,
    number: 1,
    title: "An Example Measure",
    election_date: "2024-11-05",
    support: YES_ON_EXAMPLES,
    oppose: {
      raised: 150,
      in_kind: 0,
      spending: 0,
      committee_count: 1,
      committees: [
        {
          committee_id: "MA-90401",
          name: "No on One Example",
          raised: 150,
          in_kind: 0,
          is_shared: false,
        },
      ],
      top_donors: [
        {
          rank: 1,
          kind: "donor",
          donor_id: DONOR_IDS.marlowe,
          organization_key: null,
          committee_id: null,
          name: "MARLOWE, AUGUSTINE MR.",
          amount: 100,
        },
        {
          rank: 2,
          kind: "committee",
          donor_id: null,
          organization_key: null,
          committee_id: "MA-90100",
          name: "Examplia Teachers PAC",
          amount: 40,
        },
        {
          rank: 3,
          kind: "contributor",
          donor_id: null,
          organization_key: null,
          committee_id: null,
          name: "Sample, Sam",
          amount: 10,
        },
      ],
    },
  },
  "2": {
    measure_id: "MA-2024-question-2",
    state: "MA",
    cycle: 2024,
    number: 2,
    title: "Another Example Measure",
    election_date: "2024-11-05",
    support: { ...YES_ON_EXAMPLES, spending: 0 },
    oppose: { ...EMPTY_SIDE, spending: 60 },
  },
};

/** The cycle's list of them, for a `StateCycle` whose build holds them. */
export const MA_MEASURE_LIST: BallotMeasureSummary[] = Object.values(MA_MEASURES);

const NO_OUTSIDE_SPENDING: OutsideSpending = {
  independent_expenditure: { support: null, oppose: null },
  communication_cost: { support: null, oppose: null },
  party_coordinated: null,
  electioneering_communication: null,
};

const race = (
  race: Pick<StateRaceSummary, "office" | "district" | "slug"> & Partial<StateRaceSummary>,
): StateRaceSummary => ({
  race_id: `MA-2024-${race.office}-${race.district}`,
  cycle: 2024,
  state: "MA",
  is_special: false,
  candidate_count: 0,
  total_individual: 0,
  total_committee: 0,
  total_jfc_transfers: null,
  ie_support: null,
  ie_oppose: null,
  reported_cash_on_hand: null,
  total_operating_expenditures: null,
  ...race,
});

const SPECIAL = race({
  race_id: "MA-2024-H-349-special",
  office: "H",
  district: "349",
  slug: "ma/2024/house/6th-worcester-special",
  is_special: true,
  candidate_count: 1,
  total_individual: 125,
  total_committee: 280,
  reported_cash_on_hand: 1990,
});
const AMESBURY = race({
  office: "mayor",
  district: "4007",
  slug: "ma/2024/mayor/amesbury",
  candidate_count: 2,
});
const GOVERNOR = race({
  race_id: "MA-2022-statewide-1109",
  cycle: 2022,
  office: "statewide",
  district: "1109",
  slug: "ma/2022/statewide/governor",
});

export const MA_RACES: StateOfficeRaces[] = [
  {
    office: "governors_council",
    races: [
      race({
        office: "governors_council",
        district: "1101",
        slug: "ma/2024/governors-council/1st-district",
      }),
    ],
  },
  {
    office: "S",
    races: [race({ office: "S", district: "105", slug: "ma/2024/senate/cape-and-islands" })],
  },
  {
    office: "H",
    races: [race({ office: "H", district: "349", slug: "ma/2024/house/6th-worcester" }), SPECIAL],
  },
  { office: "mayor", races: [AMESBURY] },
];

const candidate = (
  candidate: Pick<StateRaceCandidate, "candidate_id" | "name"> & Partial<StateRaceCandidate>,
): StateRaceCandidate => ({
  party: null,
  incumbent_challenger_open: null,
  principal_committee_id: candidate.candidate_id,
  total_individual: 0,
  total_committee: 0,
  total_jfc_transfers: null,
  self_funding: 0,
  ie_support: null,
  ie_oppose: null,
  outside_spending: NO_OUTSIDE_SPENDING,
  total_operating_expenditures: null,
  reported: null,
  itemized_total: 0,
  coverage: null,
  on_ballot: null,
  ...candidate,
});

const racePage = (summary: StateRaceSummary, page: Partial<StateRace> = {}): StateRace => ({
  ...summary,
  outside_spending: NO_OUTSIDE_SPENDING,
  outside_spending_total: null,
  candidates: [],
  top_committees: [],
  top_spenders: [],
  top_donors: [],
  ...page,
});

/** The race pages by slug: one with no ballot flag, one with a candidate each way, one empty. */
export const MA_RACE_PAGES: Record<string, StateRace> = {
  [SPECIAL.slug]: racePage(SPECIAL, {
    candidates: [
      candidate({
        candidate_id: "MA-90001",
        name: "Example, Pat",
        party: "DEM",
        total_individual: 125,
        total_committee: 280,
        self_funding: 1500,
        itemized_total: 260,
        reported: {
          source_file: "year_end",
          receipts: 2015,
          disbursements: 75,
          cash_on_hand_end: 1990,
          debts_owed_by: 1000,
        },
      }),
    ],
    top_committees: [
      {
        rank: 1,
        committee_id: "MA-90100",
        name: "Examplia Teachers PAC",
        amount: 230,
        kind: "contribution",
      },
    ],
  }),
  [AMESBURY.slug]: racePage(AMESBURY, {
    candidates: [
      candidate({ candidate_id: "MA-90002", name: "Sample, Sam", on_ballot: true }),
      candidate({ candidate_id: "MA-90005", name: "Placeholder, Lee", on_ballot: false }),
    ],
  }),
  [GOVERNOR.slug]: racePage(GOVERNOR),
};

/** The figures a state's reports give; every line only the FEC has is null. */
const REPORTED: ReportedTotals = {
  source_file: "year_end",
  period_start: "2024-01-01",
  period_end: "2024-01-31",
  receipts: 2015,
  disbursements: 75,
  cash_on_hand_start: 50,
  cash_on_hand_end: 1990,
  debts_owed_by: 1000,
  debts_owed_to: null,
  individual_itemized: null,
  individual_unitemized: 0,
  individual_total: null,
  individual_refunds: null,
  party_contributions: null,
  other_committee_contributions: null,
  candidate_contributions: null,
  candidate_loans: 1000,
  other_loans: null,
  candidate_loan_repayments: null,
  other_loan_repayments: null,
  transfers_in: null,
  transfers_out: null,
  independent_expenditures: null,
  party_coordinated: null,
  operating_expenditures: null,
  federal_funds: null,
};

export const MA_CANDIDATE_CYCLE: CandidateCycle = {
  cycle: 2024,
  race_id: SPECIAL.race_id,
  race_slug: SPECIAL.slug,
  total_individual: 125,
  total_committee: 280,
  total_jfc_transfers: null,
  self_funding: 1500,
  ie_support: null,
  ie_oppose: null,
  outside_spending: NO_OUTSIDE_SPENDING,
  contributor_count: null,
  reported: REPORTED,
  reported_includes_converted_committee: false,
  itemized_total: 260,
  coverage: null,
  top_donors: [],
  gift_sizes: [{ bucket: "unitemized", amount: 0, donors: null }],
  loans: [],
  bundlers: [],
};

export const MA_CANDIDATE: Candidate = {
  candidate_id: "MA-90001",
  jurisdiction: "MA",
  name: "Example, Pat",
  party: "DEM",
  office: "H",
  state: "MA",
  district: "349",
  cycles: [MA_CANDIDATE_CYCLE],
  leadership_pacs: [],
};

export const MA_COMMITTEE_CYCLE: CommitteeCycle = {
  cycle: 2024,
  total_individual: 125,
  self_funding: 1500,
  total_from_committees: 280,
  total_from_organizations: 110,
  total_to_candidates: 0,
  total_returned_by_candidates: 0,
  total_non_contribution_account: null,
  total_refunds: -25,
  ie_total: null,
  communication_cost_total: null,
  party_coordinated_total: null,
  electioneering_total: null,
  outside_spending_total: null,
  reported: REPORTED,
  itemized_total: 260,
  coverage: null,
  total_operating_expenditures: null,
  is_leadership_pac: false,
  sponsor: null,
  is_lobbyist_pac: false,
  bundled_total: null,
  spending_by_category: [],
  top_payees: [],
  top_recipients: [],
  top_donors: [],
  top_organizations: [
    { rank: 1, name: "Example Widgets LLC", organization_key: "EXAMPLE WIDGETS", amount: 25 },
  ],
  loans: [],
  debts: [],
  ballot_measures: [],
};

export const MA_COMMITTEE: Committee = {
  committee_id: "MA-90001",
  jurisdiction: "MA",
  name: "Friends of Pat Example",
  type: "H",
  designation: "P",
  party: "DEM",
  connected_org: null,
  is_conduit: false,
  cycles: [MA_COMMITTEE_CYCLE],
};

/** MARLOWE once Massachusetts' givers are resolved: two gifts there in 2024, none in 2022. */
export const DONOR_OF_BOTH: Donor = {
  ...DONOR_MARLOWE,
  total_all_cycles: 29125,
  jurisdictions: [
    ...DONOR_MARLOWE.jurisdictions,
    { jurisdiction: "MA", amount: 125, contribution_count: 2 },
  ],
  cycles: [
    DONOR_MARLOWE.cycles[0],
    { jurisdiction: "MA", cycle: 2024, amount: 125, contribution_count: 2 },
    DONOR_MARLOWE.cycles[1],
  ],
  top_recipients: [
    ...DONOR_MARLOWE.top_recipients,
    {
      rank: 5,
      jurisdiction: "MA",
      recipient_kind: "candidate",
      recipient_id: "MA-90001",
      name: "Example, Pat",
      amount: 125,
    },
  ],
};

const [NEWEST] = MARLOWE_CONTRIBUTIONS;
const TO_EXAMPLE: Contribution = {
  ...NEWEST,
  jurisdiction: "MA",
  recipient_committee_id: "MA-90001",
  candidate_id: "MA-90001",
};

/** Their gifts, newest first: the second in Massachusetts has a federal one's record id and date. */
export const GIFTS_OF_BOTH: Contribution[] = [
  { ...TO_EXAMPLE, source_record_id: "1", date: "2024-08-02", amount: 100 },
  { ...TO_EXAMPLE, amount: 25 },
  ...MARLOWE_CONTRIBUTIONS,
];

/** A state's top-donor list once its givers are resolved. */
export const MA_TOP_DONORS: TopDonor[] = [
  { rank: 1, donor_id: DONOR_IDS.marlowe, display_name: "MARLOWE, AUGUSTINE MR.", amount: 125 },
];

/** The coverage of a state, or of one of its cycles, once its givers are resolved. */
export const donorsLoaded = <T extends Pick<State, "loaded" | "not_loaded">>(coverage: T): T => ({
  ...coverage,
  loaded: ["donor", ...coverage.loaded],
  not_loaded: coverage.not_loaded.filter((kind) => kind !== "donor"),
});

/** Handlers that say Massachusetts' donors are loaded, for before `massachusettsApi`'s. */
export const donorsLoadedApi = (): HttpHandler[] => [
  http.get("/v1/states", ({ response }) => response(200).json([donorsLoaded(MASSACHUSETTS)])),
  http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
    response(200).json(donorsLoaded(MA_CYCLE)),
  ),
];

/** Handlers that say its operating expenditures are loaded and its independent ones are not. */
export const spendingLoadedApi = (): HttpHandler[] => [
  http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
    response(200).json({
      ...MA_CYCLE,
      loaded: [...MA_CYCLE.loaded, "operating_expenditure"],
      not_loaded: MA_CYCLE.not_loaded.filter((kind) => kind !== "operating_expenditure"),
    }),
  ),
];

/** A payee that federal committees and MA-90001 paid, as the API's own tests have it. */
export const PAYEE_OF_BOTH: Payee = {
  ...PAYEE_BLUE_HARBOR,
  total_all_cycles: 12545,
  first_cycle: 2022,
  jurisdictions: [
    { jurisdiction: "US", total: 12500 },
    { jurisdiction: "MA", total: 45 },
  ],
  cycles: [
    ...PAYEE_BLUE_HARBOR.cycles,
    { jurisdiction: "MA", cycle: 2024, total: 45, committee_count: 1 },
    { jurisdiction: "US", cycle: 2022, total: 2000, committee_count: 1 },
  ],
  top_payers: [
    ...PAYEE_BLUE_HARBOR.top_payers,
    {
      rank: 1,
      jurisdiction: "MA",
      committee_id: "MA-90001",
      committee_name: "Friends of Pat Example",
      candidate_id: "MA-90001",
      candidate_name: "Example, Pat",
      amount: 45,
    },
  ],
};

/** The API with Massachusetts live, for `renderApp`'s `handlers`: its own answers go first. */
export const massachusettsApi = (): HttpHandler[] => [
  http.get("/v1/states", ({ response }) => response(200).json([MASSACHUSETTS])),
  http.get("/v1/states/{state}/cycles/{cycle}", ({ params, response }) =>
    params.state === "MA" && params.cycle === "2024"
      ? response(200).json(MA_CYCLE)
      : response(404).json(problem(404, "Not Found", `No cycle ${params.cycle}.`)),
  ),
  http.get("/v1/states/{state}/cycles/{cycle}/races", ({ params, response }) =>
    params.state === "MA" && params.cycle === "2024"
      ? response(200).json(MA_RACES)
      : response(404).json(problem(404, "Not Found", `No cycle ${params.cycle}.`)),
  ),
  http.get("/v1/states/{state}/races/{cycle}/{office}/{place}", ({ params, response }) => {
    const slug = `ma/${params.cycle}/${params.office}/${params.place}`;
    const page = params.state === "MA" ? MA_RACE_PAGES[slug] : undefined;
    return page
      ? response(200).json(page)
      : response(404).json(problem(404, "Not Found", `No race ${slug}.`));
  }),
  http.get("/v1/states/{state}/measures/{cycle}/{number}", ({ params, response }) => {
    const measure =
      params.state === "MA" && params.cycle === "2024" ? MA_MEASURES[params.number] : undefined;
    return measure
      ? response(200).json(measure)
      : response(404).json(problem(404, "Not Found", `No ballot measure ${params.number}.`));
  }),
  http.get("/v1/candidates/{candidate_id}", ({ response }) => response(200).json(MA_CANDIDATE)),
  http.get("/v1/committees/{committee_id}", ({ response }) => response(200).json(MA_COMMITTEE)),
];
