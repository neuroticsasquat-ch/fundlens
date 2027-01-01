import { act, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { http } from "../test/api";
import { renderApp } from "../test/app";
import { PAYEE_LOOKUP_MORRISON } from "../test/fixtures";

describe("SearchPage", () => {
  it("asks for two characters and sends nothing for fewer", async () => {
    const queries: string[] = [];
    renderApp("/search?q=c", {
      handlers: [
        http.get("/v1/search", ({ request, response }) => {
          queries.push(new URL(request.url).search);
          return response(200).json([]);
        }),
      ],
    });

    expect(await screen.findByText("Type at least two characters to search.")).toBeInTheDocument();
    expect(queries).toEqual([]);
    expect(document.title).toBe("Search: c · fundlens");
  });

  it("lists the hits grouped by kind, linked, with their kind and aliases", async () => {
    renderApp("/search?q=calloway");

    const candidates = await screen.findByRole("region", { name: "Candidates" });
    const ruth = within(candidates).getByRole("link", { name: "CALLOWAY, RUTH" });
    expect(ruth).toHaveAttribute("href", "/candidate/H4MD05106");
    expect(within(candidates).getByText("candidate")).toBeInTheDocument();
    expect(within(candidates).getByText("CALLOWAY FOR CONGRESS")).toBeInTheDocument();

    const committees = screen.getByRole("region", { name: "Committees" });
    expect(
      within(committees)
        .getAllByRole("link")
        .map((l) => l.getAttribute("href")),
    ).toEqual(["/committee/C00800106", "/committee/C00800114"]);
    expect(screen.queryByRole("region", { name: "Races" })).not.toBeInTheDocument();
  });

  it("lists a payee hit with its badge, linked to its page", async () => {
    renderApp("/search?q=harbor");

    const payees = await screen.findByRole("region", { name: "Payees" });
    expect(
      within(payees).getByRole("link", { name: "BLUE HARBOR STRATEGIES LLC" }),
    ).toHaveAttribute("href", "/payee/6f774ca924cb0a0b");
    expect(within(payees).getByText("payee")).toBeInTheDocument();
    expect(within(payees).getByText("BLUE HARBOR STRATEGIES L.L.C.")).toBeInTheDocument();
  });

  it("lists a ballot measure, linked to its page", async () => {
    const measure = {
      kind: "ballot_measure" as const,
      id: "MA-2024-question-1",
      name: "2024 MA Question 1: An Example Measure",
      aliases: "ma/2024/question/1",
      jurisdiction: "MA",
      score: 0.9,
    };
    renderApp("/search?q=question", {
      handlers: [http.get("/v1/search", ({ response }) => response(200).json([measure]))],
    });

    const measures = await screen.findByRole("region", { name: "Ballot measures" });
    expect(within(measures).getByRole("link", { name: measure.name })).toHaveAttribute(
      "href",
      "/ma/2024/question/1",
    );
  });

  it("says when nothing matched, once the lookup has answered too", async () => {
    renderApp("/search?q=zzz");

    expect(await screen.findByText("No results for ‘zzz’.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Paid by committees" })).not.toBeInTheDocument();
  });

  it("shows no Paid by committees section when the lookup answers empty", async () => {
    let answered = false;
    renderApp("/search?q=calloway", {
      handlers: [
        http.get("/v1/payee-lookup", ({ response }) => {
          answered = true;
          return response(200).json([]);
        }),
      ],
    });

    await screen.findByRole("region", { name: "Candidates" });
    await waitFor(() => expect(answered).toBe(true));
    // A pending lookup renders nothing either: let the answer render before asserting.
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    expect(screen.queryByRole("region", { name: "Paid by committees" })).not.toBeInTheDocument();
  });

  it("lists a payee with no page under Paid by committees, a row per committee and cycle", async () => {
    renderApp("/search?q=morrison");

    const section = await screen.findByRole("region", { name: "Paid by committees" });
    // Found only by the lookup: that is a result, so the page does not say there are none.
    expect(screen.queryByText(/No results/)).not.toBeInTheDocument();
    expect(within(section).getByText(/A name is not a person/)).toBeInTheDocument();

    const block = within(section).getByRole("region", { name: "MORRISON, AVERY" });
    const rows = within(block).getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell").map((c) => c.textContent))).toEqual([
      ["2024", "CALLOWAY FOR CONGRESS", "UPPER MARLBORO", "MD", "$2,500", "1"],
      ["2024", "OKAFOR FOR MARYLAND", "ANNAPOLIS", "MD", "$750", "1"],
    ]);
    expect(within(block).getByRole("link", { name: "OKAFOR FOR MARYLAND" })).toHaveAttribute(
      "href",
      "/committee/C00800103?cycle=2024",
    );
  });

  it("heads a key by its most-paid spelling and says when its rows were capped", async () => {
    const morrison = PAYEE_LOOKUP_MORRISON[0]!;
    renderApp("/search?q=avery", {
      handlers: [
        http.get("/v1/payee-lookup", ({ response }) =>
          response(200).json([
            {
              ...morrison,
              group_count: 140,
              groups: morrison.groups.map((group, index) =>
                index === 0 ? { ...group, name: "MORRISON, AVERY J." } : group,
              ),
            },
          ]),
        ),
      ],
    });

    const section = await screen.findByRole("region", { name: "Paid by committees" });
    expect(within(section).getByRole("heading", { name: "MORRISON, AVERY J." })).toBeInTheDocument();
    expect(within(section).getByText(/newest 2 of 140 committees and cycles shown/)).toBeInTheDocument();
  });

  it("asks search engines not to index the page while it is mounted", async () => {
    const robots = () => document.head.querySelector('meta[name="robots"]');
    const { router } = renderApp("/search?q=zzz");

    await screen.findByText("No results for ‘zzz’.");
    expect(robots()).toHaveAttribute("content", "noindex");

    await act(() => router.navigate("/committee/C00800103"));
    await screen.findByRole("heading", { level: 1, name: "OKAFOR FOR MARYLAND" });
    expect(robots()).toBeNull();
  });
});
