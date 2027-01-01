import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BallotMeasure } from "../api/client";
import { http } from "../test/api";
import { renderApp } from "../test/app";
import {
  donorsLoadedApi,
  MA_COMMITTEE,
  MA_COMMITTEE_CYCLE,
  MA_CYCLE,
  MA_MEASURE_LIST,
  MA_MEASURES,
  massachusettsApi,
} from "../test/massachusetts";

const open = (path: string, first: Parameters<typeof renderApp>[1] = {}) =>
  renderApp(path, { handlers: [...(first.handlers ?? []), ...massachusettsApi()] });

/** The page of question 1 once donors are loaded, with `measure` in place of the fixture's. */
const openMeasure = (measure: BallotMeasure) =>
  open("/ma/2024/question/1", {
    handlers: [
      http.get("/v1/states/{state}/measures/{cycle}/{number}", ({ response }) =>
        response(200).json(measure),
      ),
      ...donorsLoadedApi(),
    ],
  });

const heading = (name: string) => screen.findByRole("heading", { level: 1, name });
const section = (name: string) => screen.getByRole("region", { name });
/** A table's body, row by row, each cell's text. */
const body = (name: string) =>
  within(section(name))
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map((cell) => cell.textContent));
const link = (region: string, name: string) =>
  within(section(region)).getByRole("link", { name }).getAttribute("href");

const [ONE, TWO] = MA_MEASURE_LIST.map(({ number }) => MA_MEASURES[number]);

describe("/ma/:cycle/question/:number", () => {
  it("has the money for and against side by side, each side's committees and top donors", async () => {
    open("/ma/2024/question/1", { handlers: donorsLoadedApi() });

    expect(await heading("Question 1: An Example Measure")).toBeInTheDocument();
    expect(
      screen.getByText("2024 Massachusetts ballot measure · election of 2024-11-05"),
    ).toBeInTheDocument();
    expect(document.title).toBe("2024 Massachusetts Question 1: An Example Measure · fundlens");
    expect(
      within(section("Money for and against"))
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["For", "Against"]);
    expect(body("Money for and against")).toEqual([
      ["Raised", "$403", "$150"],
      ["In kind", "$50", "$0"],
      ["Spent by others", "$250", "$0"],
    ]);
    expect(body("Committees against")).toEqual([["No on One Example", "$150", "$0"]]);
    expect(link("Committees against", "No on One Example")).toBe("/committee/MA-90401");
    await screen.findByRole("region", { name: "Top donors for" });
    expect(body("Top donors for")).toEqual([["1", "Example Widgets LLCOrganization", "$450"]]);
    expect(within(section("Top donors for")).queryByRole("link")).not.toBeInTheDocument();
    expect(body("Top donors against")).toEqual([
      ["1", "MARLOWE, AUGUSTINE MR.", "$100"],
      ["2", "Examplia Teachers PACCommittee", "$40"],
      ["3", "Sample, SamNot matched to a donor", "$10"],
    ]);
    expect(link("Top donors against", "MARLOWE, AUGUSTINE MR.")).toBe("/donor/412");
    expect(link("Top donors against", "Examplia Teachers PAC")).toBe("/committee/MA-90100");
    expect(screen.getByText(/may be listed more than once/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All 2024 Massachusetts ballot measures" })).toHaveAttribute(
      "href",
      "/ma/2024#ballot-measures",
    );
  });

  it("says so where a side has no committee, beside what others spent on it", async () => {
    open("/ma/2024/question/2", { handlers: donorsLoadedApi() });

    await heading("Question 2: Another Example Measure");
    expect(body("Money for and against")).toEqual([
      ["Raised", "$403", "$0"],
      ["In kind", "$50", "$0"],
      ["Spent by others", "$0", "$60"],
    ]);
    expect(section("Committees against")).toHaveTextContent("No committee is against the measure.");
    expect(await screen.findByRole("region", { name: "Top donors against" })).toHaveTextContent(
      "No committee is against the measure, so nobody has given to one.",
    );
    expect(screen.queryByText(/may be listed more than once/)).not.toBeInTheDocument();
  });

  it("marks a committee that is on another measure too, and says what that means", async () => {
    open("/ma/2024/question/1");

    await heading("Question 1: An Example Measure");
    expect(within(section("Committees for")).getByText("Shared")).toBeInTheDocument();
    expect(within(section("Committees against")).queryByText("Shared")).not.toBeInTheDocument();
    expect(screen.getByText(/^Shared: the committee is on another/)).toBeInTheDocument();
  });

  it("explains no shared committee where there is none", async () => {
    openMeasure({ ...ONE, support: TWO.oppose });

    await heading("Question 1: An Example Measure");
    expect(screen.queryByText(/^Shared/)).not.toBeInTheDocument();
  });

  it("gives a committee that has filed nothing by its id, with no link and no figures", async () => {
    const unfiled = { committee_id: "MA-90402", name: null, raised: null, in_kind: null };
    openMeasure({
      ...ONE,
      oppose: {
        ...ONE.oppose,
        raised: null,
        in_kind: null,
        committees: [{ ...unfiled, is_shared: false }],
        top_donors: [],
      },
    });

    await heading("Question 1: An Example Measure");
    expect(body("Money for and against").slice(0, 2)).toEqual([
      ["Raised", "$403", "not reported"],
      ["In kind", "$50", "—"],
    ]);
    expect(body("Committees against")).toEqual([["OCPF 90402", "not reported", "—"]]);
    expect(within(section("Committees against")).queryByRole("link")).not.toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Top donors against" })).toHaveTextContent(
      "No itemized gift to the side's committees.",
    );
  });

  it("leaves out a figure the state's build has for neither side", async () => {
    const without = (side: BallotMeasure["support"]) => ({
      ...side,
      in_kind: null,
      spending: null,
      committees: side.committees.map((committee) => ({ ...committee, in_kind: null })),
    });
    openMeasure({ ...ONE, support: without(ONE.support), oppose: without(ONE.oppose) });

    await heading("Question 1: An Example Measure");
    expect(body("Money for and against")).toEqual([["Raised", "$403", "$150"]]);
    expect(body("Committees against")).toEqual([["No on One Example", "$150"]]);
    expect(section("Money for and against")).not.toHaveTextContent("In kind");
  });

  it("shows ten of a long list of donors until asked for all", async () => {
    const [giver] = ONE.support.top_donors;
    const donors = Array.from({ length: 12 }, (_, index) => ({ ...giver, rank: index + 1 }));
    openMeasure({ ...ONE, support: { ...ONE.support, top_donors: donors } });

    await screen.findByRole("region", { name: "Top donors for" });
    expect(body("Top donors for")).toHaveLength(10);
    fireEvent.click(screen.getByRole("button", { name: "Show all 12" }));
    expect(body("Top donors for")).toHaveLength(12);
    expect(screen.queryByRole("button", { name: /^Show all/ })).not.toBeInTheDocument();
  });

  it("has no top donors while the cycle's donors are not loaded", async () => {
    open("/ma/2024/question/1");

    await screen.findByRole("region", { name: "What is loaded" });
    expect(screen.queryByRole("region", { name: /^Top donors/ })).not.toBeInTheDocument();
  });

  it("says when there is no such question", async () => {
    open("/ma/2024/question/9");

    expect(await heading("No Massachusetts question 9 in 2024")).toBeInTheDocument();
  });

  it.each(["/ma/2024/question/first", "/ma/2024/question/0", "/zz/2024/question/1"])(
    "is no page at %s",
    async (path) => {
      open(path);

      expect(await heading("Not found")).toBeInTheDocument();
    },
  );

  it("goes to the cycle's page when another cycle is picked", async () => {
    const { router } = open("/ma/2024/question/1");

    await heading("Question 1: An Example Measure");
    fireEvent.click(screen.getByRole("combobox", { name: "Cycle" }));
    fireEvent.click(await screen.findByRole("option", { name: "2022" }));
    expect(router.state.location.pathname).toBe("/ma/2022");
  });
});

describe("a cycle's ballot measures", () => {
  it("are above its races, each linked to its page with both sides' money", async () => {
    open("/ma/2024", {
      handlers: [
        http.get("/v1/states/{state}/cycles/{cycle}", ({ response }) =>
          response(200).json({ ...MA_CYCLE, ballot_measures: MA_MEASURE_LIST }),
        ),
      ],
    });

    await screen.findByRole("region", { name: "Ballot measures" });
    expect(screen.getAllByRole("heading", { level: 2 })[0]).toHaveTextContent("Ballot measures");
    expect(body("Ballot measures")).toEqual([
      ["Question 1: An Example Measure", "$403", "$50", "$150", "$0"],
      ["Question 2: Another Example Measure", "$403", "$50", "$0", "$0"],
    ]);
    expect(link("Ballot measures", "Question 1: An Example Measure")).toBe("/ma/2024/question/1");
  });

  it("have no section in a cycle with none", async () => {
    open("/ma/2024");

    await screen.findByRole("region", { name: "What is loaded" });
    expect(screen.queryByRole("region", { name: "Ballot measures" })).not.toBeInTheDocument();
  });
});

describe("a ballot committee's page", () => {
  const measures = MA_MEASURE_LIST.map(({ measure_id, number, title }) => ({
    measure_id,
    number,
    title,
    side: number === 1 ? ("support" as const) : ("oppose" as const),
  }));
  const openWith = (ballot_measures: typeof measures) =>
    open("/committee/MA-90400", {
      handlers: [
        http.get("/v1/committees/{committee_id}", ({ response }) =>
          response(200).json({
            ...MA_COMMITTEE,
            cycles: [{ ...MA_COMMITTEE_CYCLE, ballot_measures }],
          }),
        ),
      ],
    });

  it("links to each of its questions, with its side", async () => {
    openWith(measures);

    const listed = await screen.findByRole("region", { name: "Ballot measures" });
    expect(listed).toHaveTextContent(
      "ForQuestion 1: An Example MeasureAgainstQuestion 2: Another Example Measure",
    );
    expect(link("Ballot measures", "Question 2: Another Example Measure")).toBe(
      "/ma/2024/question/2",
    );
    expect(listed).toHaveTextContent("counted whole on each measure's page");
  });

  it("says nothing of sharing where it is on one", async () => {
    openWith(measures.slice(0, 1));

    expect(await screen.findByRole("region", { name: "Ballot measures" })).not.toHaveTextContent(
      "counted whole",
    );
  });

  it("has no such section where it is on none, or the answer predates the field", async () => {
    openWith(undefined as unknown as typeof measures);

    await heading("Friends of Pat Example");
    expect(screen.queryByRole("region", { name: "Ballot measures" })).not.toBeInTheDocument();
  });
});
