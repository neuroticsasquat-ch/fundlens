import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { http } from "../test/api";
import { renderApp } from "../test/app";
import { allOptions } from "../test/echarts";
import {
  donorsLoadedApi,
  MA_CANDIDATE,
  MA_CANDIDATE_CYCLE,
  MA_COMMITTEE,
  MA_COMMITTEE_CYCLE,
  MA_CYCLE,
  MASSACHUSETTS,
  MA_RACE_PAGES,
  MA_TOP_DONORS,
  massachusettsApi,
  spendingLoadedApi,
} from "../test/massachusetts";
import { problem } from "../test/fixtures";
import { figures } from "../test/reported";

const open = (path: string, first: Parameters<typeof renderApp>[1] = {}) =>
  renderApp(path, { handlers: [...(first.handlers ?? []), ...massachusettsApi()] });

const main = () => within(screen.getByRole("main"));
const heading = (name: string) => screen.findByRole("heading", { level: 1, name });
const headers = (table: HTMLElement) =>
  within(table)
    .getAllByRole("columnheader")
    .map((header) => header.textContent?.replace(/ [▲▼]$/, ""));
const sections = () => screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);

const NOTE =
  "Figures are from the Massachusetts Office of Campaign and Political Finance (OCPF), " +
  "downloaded 2026-12-25. Loaded: contributions from individuals, money between committees, and " +
  "money from organizations. Not loaded yet, so left out rather than shown as zero: donors, " +
  "ballot measures, operating expenditures, independent expenditures, and electioneering " +
  "communications. Methodology";

describe("/ma", () => {
  it("shows the newest cycle's totals, the coverage note, each office and earlier cycles", async () => {
    open("/ma");

    expect(await heading("Who funds Massachusetts races.")).toBeInTheDocument();
    const raised = await main().findByRole("link", { name: /^Raised/ });
    expect(raised).toHaveTextContent("$1.7K");
    expect(raised).toHaveAttribute("href", "/ma/2024");
    expect(main().getByRole("link", { name: /^Races/ })).toHaveTextContent("210");
    expect(main().getByText("2024 cycle · data as of 2026-12-25")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "What is loaded" })).toHaveTextContent(NOTE);
    for (const [office, anchor] of [
      ["Governor's Council", "governors-council"],
      ["Senate", "senate"],
      ["House", "house"],
      ["Mayor", "mayor"],
    ]) {
      expect(
        await main().findByRole("link", { name: `${office} Every ${office} race in 2024` }),
      ).toHaveAttribute("href", `/ma/2024#${anchor}`);
    }
    expect(main().getByRole("link", { name: "2022" })).toHaveAttribute("href", "/ma/2022");
    expect(document.title).toBe("Massachusetts · fundlens");
  });

  it("says nothing of what is not loaded once everything is", async () => {
    const everything = [...MASSACHUSETTS.loaded, ...MASSACHUSETTS.not_loaded];
    open("/ma", {
      handlers: [
        http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
          response(200).json({
            state: "MA",
            cycle: 2024,
            race_count: 210,
            contribution_count: 7,
            total_amount: 1735,
            loaded: everything,
            not_loaded: [],
            source_date: null,
            ballot_measures: [],
          }),
        ),
      ],
    });

    const note = await screen.findByRole("region", { name: "What is loaded" });
    expect(note).toHaveTextContent(/\(OCPF\)\. Loaded: .*, and electioneering communications\./);
    expect(note).not.toHaveTextContent("Not loaded");
  });
});

describe("a state page the API answers only in part", () => {
  const failing = problem(500, "Internal Server Error", "It broke.");

  it("says the office cards could not load", async () => {
    open("/ma", {
      handlers: [
        http.get("/v1/states/{state}/cycles/{cycle}/races", ({ response }) =>
          response.untyped(Response.json(failing, { status: 500 })),
        ),
      ],
    });

    expect(await screen.findByRole("alert")).toHaveTextContent("It broke.");
    expect(screen.getByRole("region", { name: "What is loaded" })).toBeInTheDocument();
  });

  it.each(["/ma/2024", "/ma/2024/mayor/amesbury", "/candidate/MA-90001", "/committee/MA-90001"])(
    "says so on %s where the coverage note could not load",
    async (path) => {
      open(path, {
        handlers: [
          http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
            response.untyped(Response.json(failing, { status: 500 })),
          ),
        ],
      });

      expect(await screen.findByRole("alert")).toHaveTextContent("It broke.");
    },
  );
});

describe("/ma/:cycle", () => {
  it("lists the races by office, in the API's order, each linked to its page", async () => {
    open("/ma/2024");

    expect(await heading("2024 Massachusetts races")).toBeInTheDocument();
    await screen.findByRole("region", { name: "House" });
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Governor's Council",
      "Senate",
      "House",
      "Mayor",
    ]);
    const links = main()
      .getAllByRole("row")
      .flatMap((row) => within(row).queryAllByRole("link"));
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["1st District", "/ma/2024/governors-council/1st-district"],
      ["Cape and Islands", "/ma/2024/senate/cape-and-islands"],
      ["6th Worcester", "/ma/2024/house/6th-worcester"],
      ["6th Worcester special", "/ma/2024/house/6th-worcester-special"],
      ["Amesbury", "/ma/2024/mayor/amesbury"],
    ]);
    expect(await screen.findByText("210 races · $1.7K raised")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "What is loaded" })).toHaveTextContent(NOTE);
    expect(document.title).toBe("2024 Massachusetts races · fundlens");
  });

  it("gives each race's candidates' totals, and no column for money no state has", async () => {
    open("/ma/2024");

    const link = await screen.findByRole("link", { name: "6th Worcester special" });
    expect(link.closest("tr")).toHaveTextContent("6th Worcester special1$125$280$405");
    expect(headers(link.closest("table")!)).toEqual([
      "Race",
      "Candidates",
      "From individuals",
      "From committees",
      "Total",
    ]);
  });

  it("says when the state has no such cycle", async () => {
    open("/ma/2010");

    expect(await screen.findByText("No 2010 cycle of Massachusetts.")).toBeInTheDocument();
    expect(main().getByRole("link", { name: "Massachusetts" })).toHaveAttribute("href", "/ma");
  });
});

describe("/ma/:cycle/:office/:place", () => {
  it("marks who was on the ballot and who was not, where the state says", async () => {
    open("/ma/2024/mayor/amesbury");

    expect(await heading("2024 Massachusetts Mayor · Amesbury")).toBeInTheDocument();
    const row = (name: string) => screen.getByRole("link", { name }).closest("tr")!;
    expect(within(row("Sample, Sam")).getByText("On the ballot")).toBeInTheDocument();
    expect(within(row("Placeholder, Lee")).getByText("Not on the ballot")).toBeInTheDocument();
    expect(headers(screen.getByRole("table"))).toEqual([
      "Candidate",
      "Ballot",
      // Nobody in a city's nonpartisan race has a party.
      "From individuals",
      "From committees",
      "Self-funding",
      "Total",
    ]);
    expect(screen.getByText(/^Ballot: whether OCPF marks/)).toBeInTheDocument();
  });

  it("shows no ballot mark where the state gives none, and only the money it has", async () => {
    open("/ma/2024/house/6th-worcester-special");

    expect(await heading("2024 Massachusetts House · 6th Worcester")).toBeInTheDocument();
    expect(main().getByText("Special")).toBeInTheDocument();
    const candidates = screen.getByRole("region", { name: "Candidates" });
    expect(headers(within(candidates).getByRole("table"))).toEqual([
      "Candidate",
      "Party",
      "From individuals",
      "From committees",
      "Self-funding",
      "Total",
      "Cash on hand",
    ]);
    expect(within(candidates).getByRole("link", { name: "Example, Pat" })).toHaveAttribute(
      "href",
      "/candidate/MA-90001",
    );
    expect(candidates).not.toHaveTextContent(/ballot/i);
    expect(candidates).toHaveTextContent("each campaign reported to OCPF");
    expect(screen.getByRole("region", { name: "Top contributing committees" })).toHaveTextContent(
      "Examplia Teachers PAC$230",
    );
    expect(screen.queryByRole("region", { name: "Top donors" })).not.toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "What is loaded" })).toHaveTextContent(NOTE);
  });

  it("says when the committees that gave have no page", async () => {
    const slug = "ma/2024/house/6th-worcester-special";
    open(`/${slug}`, {
      handlers: [
        http.get("/v1/states/{state}/races/{cycle}/{office}/{place}", ({ response }) =>
          response(200).json({ ...MA_RACE_PAGES[slug], top_committees: [] }),
        ),
      ],
    });

    expect(
      await screen.findByText("fundlens has no page for the committees that gave in this race."),
    ).toBeInTheDocument();
  });

  it("names a statewide race by its office, and says when nobody runs", async () => {
    open("/ma/2022/statewide/governor");

    expect(await heading("2022 Massachusetts Governor")).toBeInTheDocument();
    expect(main().getByRole("link", { name: "All 2022 races" })).toHaveAttribute(
      "href",
      "/ma/2022",
    );
  });

  it("says when there is no such race", async () => {
    open("/ma/2024/mayor/boston");

    expect(await heading("No Massachusetts race at mayor/boston in 2024")).toBeInTheDocument();
    expect(main().getByRole("link", { name: "All 2024 Massachusetts races" })).toHaveAttribute(
      "href",
      "/ma/2024",
    );
  });
});

describe("a state's candidate", () => {
  it("is named with the state, their seat and OCPF's id, over the coverage note", async () => {
    open("/candidate/MA-90001");

    await heading("Example, Pat");
    expect(
      screen.getByText("Massachusetts · House · 6th Worcester special · OCPF 90001"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "House · 6th Worcester special" })).toHaveAttribute(
      "href",
      "/ma/2024/house/6th-worcester-special",
    );
    expect(await screen.findByRole("region", { name: "What is loaded" })).toHaveTextContent(NOTE);
  });

  it("has only the office named when it was not up", async () => {
    open("/candidate/MA-90001", {
      handlers: [
        http.get("/v1/candidates/{candidate_id}", ({ response }) =>
          response(200).json({
            ...MA_CANDIDATE,
            office: "city_council",
            cycles: [{ ...MA_CANDIDATE_CYCLE, race_id: null, race_slug: null }],
          }),
        ),
      ],
    });

    expect(await screen.findByText("Massachusetts · City Council · OCPF 90001")).toBeInTheDocument();
  });

  it("has no section, column or bar for what the state has no data for", async () => {
    open("/candidate/MA-90001");

    await heading("Example, Pat");
    expect(headers(screen.getByRole("table", { name: "" }))).toEqual([
      "Cycle",
      "Race",
      "From individuals",
      "From committees",
      "Self-funding",
      "Total",
    ]);
    expect(sections()).toEqual(["Reported to OCPF", "Contributions"]);
    await waitFor(() => expect(allOptions()).not.toHaveLength(0));
    expect((allOptions()[0].series as { name: string }[]).map(({ name }) => name)).toEqual([
      "From individuals",
      "From committees",
      "Self-funding",
    ]);
    expect(figures(screen.getByRole("region", { name: "Reported to OCPF" }))).toEqual([
      ["Raised", "$2,015"],
      ["Spent", "$75"],
      ["Cash on hand", "$1,990"],
      ["Debts", "$1,000"],
      ["Loans from the candidate", "$1,000"],
      ["Unitemized from individuals", "$0"],
      ["Itemized by fundlens", "$260"],
    ]);
    expect(screen.getByRole("main")).not.toHaveTextContent(/FEC(?! bulk| and)/);
  });

  it("says whose files lack their reported totals", async () => {
    open("/candidate/MA-90001", {
      handlers: [
        http.get("/v1/candidates/{candidate_id}", ({ response }) =>
          response(200).json({
            ...MA_CANDIDATE,
            cycles: [{ ...MA_CANDIDATE_CYCLE, reported: null, itemized_total: null }],
          }),
        ),
      ],
    });

    expect(
      await screen.findByText("OCPF's files have no reported totals for this candidate in 2024."),
    ).toBeInTheDocument();
  });
});

describe("a state's committee", () => {
  it("is named with the state and OCPF's id, over the coverage note", async () => {
    open("/committee/MA-90001");

    await heading("Friends of Pat Example");
    expect(
      screen.getByText(
        "Massachusetts · House campaign · Principal campaign committee · OCPF 90001",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "What is loaded" })).toHaveTextContent(NOTE);
  });

  it("has no section or column for what the state has no data for", async () => {
    open("/committee/MA-90001");

    await heading("Friends of Pat Example");
    expect(headers(screen.getAllByRole("table")[0])).toEqual([
      "Cycle",
      "From individuals",
      "From committees",
      "From organizations",
      "Refunds",
      "Self-funding",
      "To candidates",
    ]);
    expect(sections()).toEqual([
      "Reported to OCPF",
      "Top recipients",
      "Top organizations",
      "Contributions received",
    ]);
    expect(screen.getByText(/^Refunds:/)).not.toHaveTextContent("FEC");
  });

  it("has no gifts to candidates where the state's are not loaded", async () => {
    open("/committee/MA-90001", {
      handlers: [
        http.get("/v1/committees/{committee_id}", ({ response }) =>
          response(200).json({
            ...MA_COMMITTEE,
            cycles: [{ ...MA_COMMITTEE_CYCLE, total_to_candidates: null }],
          }),
        ),
      ],
    });

    await heading("Friends of Pat Example");
    expect(sections()).not.toContain("Top recipients");
    expect(screen.queryByRole("columnheader", { name: /To candidates/ })).not.toBeInTheDocument();
  });
});

describe("a state committee's spending", () => {
  const PRINTER = "0123456789abcdef";
  const spent = http.get("/v1/committees/{committee_id}", ({ response }) =>
    response(200).json({
      ...MA_COMMITTEE,
      cycles: [
        {
          ...MA_COMMITTEE_CYCLE,
          total_operating_expenditures: 110,
          spending_by_category: [
            { category: "mail", amount: 75 },
            { category: "payroll", amount: 35 },
          ],
          top_payees: [
            {
              rank: 1,
              payee_key: "EXAMPLE PRINT SHOP",
              payee_id: PRINTER,
              name: "Example Print Shop",
              amount: 75,
            },
            { rank: 2, payee_key: "SAM SAMPLE", payee_id: null, name: "SAM SAMPLE", amount: 35 },
          ],
        },
      ],
    }),
  );
  const INDEPENDENT = /^Independent expenditures, .* are not shown as independent expenditures yet\.$/;
  const spending = () => screen.findByRole("region", { name: "Spending" });

  it("has its total, categories and top payees once the state's is loaded", async () => {
    open("/committee/MA-90001", { handlers: [spent, ...spendingLoadedApi()] });

    const shown = within(await spending());
    expect(shown.getByText("$110")).toBeInTheDocument();
    expect(shown.getByRole("region", { name: "By category" })).toBeInTheDocument();
    const payees = within(shown.getByRole("region", { name: "Top payees" }));
    expect(payees.getByRole("link", { name: "Example Print Shop" })).toHaveAttribute(
      "href",
      `/payee/${PRINTER}`,
    );
    expect(payees.queryByRole("link", { name: "SAM SAMPLE" })).not.toBeInTheDocument();
    expect(shown.getByText(/less than the spending it reported to OCPF\.$/)).toBeInTheDocument();
    expect(await shown.findByText(INDEPENDENT)).toBeInTheDocument();
    expect(screen.queryByText(/FEC/, { selector: "section *" })).not.toBeInTheDocument();
  });

  it("stops saying independent expenditures are missing once they are loaded", async () => {
    open("/committee/MA-90001", {
      handlers: [
        spent,
        http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
          response(200).json({
            ...MA_CYCLE,
            loaded: [...MA_CYCLE.loaded, ...MA_CYCLE.not_loaded],
            not_loaded: [],
          }),
        ),
      ],
    });

    await spending();
    await screen.findByRole("region", { name: "What is loaded" });
    expect(screen.queryByText(INDEPENDENT)).not.toBeInTheDocument();
  });

  it("says so where the committee has no counted payment", async () => {
    open("/committee/MA-90001", { handlers: spendingLoadedApi() });

    expect(
      within(await spending()).getByText(
        "OCPF's files have no counted payment by this committee in 2024.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Top payees" })).not.toBeInTheDocument();
  });
});

describe("a state's top donors", () => {
  const SPECIAL = "ma/2024/house/6th-worcester-special";
  const PAGES = [`/${SPECIAL}`, "/candidate/MA-90001", "/committee/MA-90001"];

  /** The three pages with `donors` on each list. */
  const listing = (donors: typeof MA_TOP_DONORS) => [
    http.get("/v1/states/{state}/races/{cycle}/{office}/{place}", ({ response }) =>
      response(200).json({
        ...MA_RACE_PAGES[SPECIAL],
        top_donors: donors.map((donor) => ({
          ...donor,
          candidates: [{ candidate_id: "MA-90001", amount: donor.amount }],
        })),
      }),
    ),
    http.get("/v1/candidates/{candidate_id}", ({ response }) =>
      response(200).json({
        ...MA_CANDIDATE,
        cycles: [{ ...MA_CANDIDATE_CYCLE, top_donors: donors }],
      }),
    ),
    http.get("/v1/committees/{committee_id}", ({ response }) =>
      response(200).json({
        ...MA_COMMITTEE,
        cycles: [{ ...MA_COMMITTEE_CYCLE, top_donors: donors }],
      }),
    ),
  ];

  it.each(PAGES)("are absent from %s while its donors are not loaded", async (path) => {
    // Rows all the same, so it is the coverage that leaves them out.
    open(path, { handlers: listing(MA_TOP_DONORS) });

    await screen.findByRole("region", { name: "What is loaded" });
    expect(screen.queryByRole("region", { name: "Top donors" })).not.toBeInTheDocument();
  });

  it.each(PAGES)("are on %s once its donors are loaded", async (path) => {
    open(path, { handlers: [...listing(MA_TOP_DONORS), ...donorsLoadedApi()] });

    const donors = await screen.findByRole("region", { name: "Top donors" });
    expect(within(donors).getByRole("link", { name: "MARLOWE, AUGUSTINE MR." })).toHaveAttribute(
      "href",
      "/donor/412",
    );
    expect(donors).toHaveTextContent("$125");
  });

  it.each(PAGES)("say so on %s when its donors are loaded and it has none", async (path) => {
    open(path, { handlers: [...listing([]), ...donorsLoadedApi()] });

    expect(await screen.findByRole("region", { name: "Top donors" })).toHaveTextContent(
      /No resolved individual donor/,
    );
  });
});
