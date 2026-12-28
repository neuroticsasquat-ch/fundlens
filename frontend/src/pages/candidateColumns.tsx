import { Anchor, Badge } from "@mantine/core";
import { Link } from "react-router";
import type { RaceCandidate } from "../api/client";
import type { Column } from "../components/DataTable";
import { availableMoney, DASH, money, reportedMoney } from "../components/format";
import { candidateName, candidateTotal } from "../domain/candidates";
import { partyColour } from "../theme";

// FEC's incumbent/challenger/open code (`CAND_ICI`).
const SEAT_STATUS: Record<string, string> = { I: "Incumbent", C: "Challenger", O: "Open" };

/** A race's candidates: a federal race's columns, which a state's page chooses from. */
export const CANDIDATE_COLUMNS: Column<RaceCandidate>[] = [
  {
    key: "name",
    header: "Candidate",
    render: (candidate) => (
      <Anchor component={Link} to={`/candidate/${candidate.candidate_id}`}>
        {candidateName(candidate)}
      </Anchor>
    ),
    sortValue: candidateName,
  },
  {
    key: "party",
    header: "Party",
    render: (candidate) =>
      candidate.party ? (
        <Badge variant="light" color={partyColour(candidate.party)}>
          {candidate.party}
        </Badge>
      ) : (
        DASH
      ),
  },
  {
    key: "status",
    header: "Status",
    render: (candidate) =>
      SEAT_STATUS[candidate.incumbent_challenger_open ?? ""] ??
      candidate.incumbent_challenger_open ??
      DASH,
  },
  {
    key: "individual",
    header: "From individuals",
    align: "right",
    render: (candidate) => money(candidate.total_individual),
    sortValue: (candidate) => candidate.total_individual,
  },
  {
    key: "committee",
    header: "From committees",
    align: "right",
    render: (candidate) => money(candidate.total_committee),
    sortValue: (candidate) => candidate.total_committee,
  },
  {
    key: "jfc",
    header: "Via joint fundraising",
    align: "right",
    render: (candidate) => money(candidate.total_jfc_transfers),
    sortValue: (candidate) => candidate.total_jfc_transfers,
  },
  {
    key: "self",
    header: "Self-funding",
    align: "right",
    render: (candidate) => money(candidate.self_funding),
    sortValue: (candidate) => candidate.self_funding,
  },
  {
    key: "total",
    header: "Total",
    align: "right",
    render: (candidate) => money(candidateTotal(candidate)),
    sortValue: candidateTotal,
  },
  // What the candidate's committees paid out to run their campaign: never taken off what they
  // raised, so beside their Total and in no sum of it. No counted payment is "not available".
  {
    key: "spending",
    header: "Spending",
    align: "right",
    render: (candidate) => availableMoney(candidate.total_operating_expenditures),
    sortValue: (candidate) => candidate.total_operating_expenditures,
  },
  // The regulator's reported figure, not fundlens's itemized money, so last and never in a total.
  {
    key: "cash-on-hand",
    header: "Cash on hand",
    align: "right",
    render: (candidate) => reportedMoney(candidate.reported?.cash_on_hand_end),
    sortValue: (candidate) => candidate.reported?.cash_on_hand_end ?? null,
  },
];
