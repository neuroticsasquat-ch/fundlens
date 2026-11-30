"""The seat calendar (spec §5.2): seat counts, Senate classes, specials, `race_id` and `slug`."""

import re
from collections import Counter
from pathlib import Path

import pytest

from fundlens.transform import seats
from fundlens.transform.seats import Filing, Race
from tests.fake_fec import zipped

CN_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/fec/2026/cn.txt"

# Seats of the states each census moved most, from the 1970 census's (in force 1972–1980) to the
# 2020 census's (from 2022), with Montana's at-large seat splitting in 2022.
EXPECTED_HOUSE = {
    1980: {"CA": 43, "TX": 24, "NY": 39, "FL": 15, "MT": 2},
    1982: {"CA": 45, "TX": 27, "NY": 34, "FL": 19, "MT": 2},
    1992: {"CA": 52, "TX": 30, "NY": 31, "FL": 23, "MT": 1},
    2002: {"CA": 53, "TX": 32, "NY": 29, "FL": 25, "MT": 1},
    2012: {"CA": 53, "TX": 36, "NY": 27, "FL": 27, "MT": 1},
    2022: {"CA": 52, "TX": 38, "NY": 26, "FL": 28, "MT": 2},
}


def counts(cycle: int) -> Counter[str]:
    """Races by kind: `voting`, `delegate`, `senate`, `senate-special`, `president`."""
    delegates = {"AS", "DC", "GU", "MP", "PR", "VI"}
    kinds: Counter[str] = Counter()
    for race in seats.races_for(cycle):
        if race.office == "H":
            kinds["delegate" if race.state in delegates else "voting"] += 1
        elif race.office == "S":
            kinds["senate-special" if race.is_special else "senate"] += 1
        else:
            kinds["president"] += 1
    return kinds


@pytest.mark.parametrize("cycle", range(1980, 2028, 2))
def test_every_cycle_has_435_voting_house_seats(cycle: int) -> None:
    assert sum(seats.house_seats(cycle).values()) == 435
    assert counts(cycle)["voting"] == 435
    assert len(seats.house_seats(cycle)) == 50


@pytest.mark.parametrize("cycle", range(1980, 2028, 2))
def test_each_cycle_follows_the_reapportionment_in_force(cycle: int) -> None:
    in_force = max(first for first in EXPECTED_HOUSE if first <= cycle)
    house = seats.house_seats(cycle)

    assert {state: house[state] for state in EXPECTED_HOUSE[in_force]} == EXPECTED_HOUSE[in_force]


@pytest.mark.parametrize(
    ("cycle", "delegates"),
    # Puerto Rico's commissioner is elected every four years; the Northern Marianas from 2008.
    [(1980, 5), (1982, 4), (2006, 4), (2008, 6), (2010, 5), (2024, 6), (2026, 5)],
)
def test_delegate_seats(cycle: int, delegates: int) -> None:
    assert counts(cycle)["delegate"] == delegates


def test_2024_has_every_house_seat_35_senate_races_and_president() -> None:
    races = {race.slug: race for race in seats.races_for(2024)}

    assert counts(2024) == {
        "voting": 435,
        "delegate": 6,
        # Class 1's 33 seats, and the California and Nebraska specials.
        "senate": 33,
        "senate-special": 2,
        "president": 1,
    }
    assert races["2024/house/MD-05"].race_id == "2024-H-MD-05"
    assert races["2024/senate/MD"].race_id == "2024-S-MD-00"
    assert races["2024/senate/NE-special"].race_id == "2024-S-NE-00-special"
    assert races["2024/president/US"].race_id == "2024-P-US-00"
    assert races["2024/house/AK-00"].district == "00"
    assert races["2024/house/PR-00"].office == "H"


def test_race_ids_and_slugs_are_unique_in_every_cycle() -> None:
    for cycle in range(1980, 2028, 2):
        races = seats.races_for(cycle)
        assert len({race.race_id for race in races}) == len(races)
        assert len({race.slug for race in races}) == len(races)


def test_president_is_up_only_every_fourth_year() -> None:
    assert [cycle for cycle in range(1980, 2028, 2) if counts(cycle)["president"]] == list(
        range(1980, 2028, 4)
    )


def test_senate_classes_rotate_every_six_years() -> None:
    assert [seats.senate_class(cycle) for cycle in (1980, 1982, 1984, 2018, 2020, 2022, 2024)] == [
        3,
        1,
        2,
        1,
        2,
        3,
        1,
    ]
    # Over any three consecutive cycles every state elects both its senators, once each.
    for start in (1980, 2020, 2022):
        up = Counter(
            race.state
            for cycle in (start, start + 2, start + 4)
            for race in seats.races_for(cycle)
            if race.office == "S" and not race.is_special
        )
        assert len(up) == 50
        assert set(up.values()) == {2}
    assert [counts(cycle)["senate"] for cycle in (2018, 2020, 2022)] == [33, 33, 34]


def test_montana_regains_its_second_district_in_2022() -> None:
    def districts(cycle: int, state: str) -> list[str]:
        return [r.district for r in seats.races_for(cycle) if r.office == "H" and r.state == state]

    assert districts(2020, "MT") == ["00"]
    assert districts(2022, "MT") == ["01", "02"]
    assert districts(2020, "WV") == ["01", "02", "03"]
    assert districts(2022, "WV") == ["01", "02"]
    assert "2022/house/MT-01" in {race.slug for race in seats.races_for(2022)}


def test_a_special_beside_the_regular_race_for_the_same_state() -> None:
    california = [r for r in seats.races_for(2022) if r.office == "S" and r.state == "CA"]

    assert [(r.race_id, r.slug) for r in california] == [
        ("2022-S-CA-00", "2022/senate/CA"),
        ("2022-S-CA-00-special", "2022/senate/CA-special"),
    ]


def test_a_standalone_pre_2018_special_is_the_only_senate_race_in_its_state() -> None:
    # The specials of 1980–2016 held in a state with no regular Senate race that cycle (NEU-2607):
    # 1983's Washington special falls in 1984's cycle.
    standalone = {
        1984: {"WA"},
        1990: {"HI", "IN"},
        1994: {"OK"},
        2000: {"GA"},
        2002: {"MO"},
        2010: {"DE", "MA", "WV"},
        2014: {"HI"},
    }
    # And those held beside the state's regular race, for the other seat or the same one (NEU-2608,
    # and NEU-2611 for 1991 PA, 2013 MA and 2013 NJ).
    beside = {
        1986: {"NC"},
        1992: {"CA", "ND", "PA"},
        1994: {"TN", "TX"},
        1996: {"KS", "OR"},
        2008: {"MS", "WY"},
        2010: {"IL", "NY"},
        2014: {"MA", "NJ", "OK", "SC"},
    }

    for cycle in range(1980, 2018, 2):
        senate = [race for race in seats.races_for(cycle) if race.office == "S"]
        specials = {race.state for race in senate if race.is_special}
        regular = {race.state for race in senate if not race.is_special}
        assert specials - regular == standalone.get(cycle, set()), cycle
        assert specials & regular == beside.get(cycle, set()), cycle
    oklahoma = [r for r in seats.races_for(1994) if r.office == "S" and r.state == "OK"]
    assert [(r.race_id, r.slug) for r in oklahoma] == [
        ("1994-S-OK-00-special", "1994/senate/OK-special")
    ]


def test_a_filing_for_a_standalone_special_matches_its_seat() -> None:
    # Inhofe and Saiki, filed for the 1994 Oklahoma and 1990 Hawaii specials, were reported as
    # unmatched before NEU-2607; Hawaii's 1990 regular seat (class 2) is not one it holds.
    assert seats.unmatched([Filing("S4OK00083", "S", "OK", "00")], seats.races_for(1994)) == []
    assert seats.unmatched([Filing("S0HI00092", "S", "HI", "00")], seats.races_for(1990)) == []


def test_a_house_special_names_its_district() -> None:
    assert Race(2024, "H", "NY", "03", is_special=True).slug == "2024/house/NY-03-special"


def test_a_special_naming_no_seat_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def specials() -> list[dict[str, str]]:
        return [{"cycle": "2024", "office": "H", "state": "MD", "district": "09", "note": ""}]

    monkeypatch.setattr(seats, "_specials", specials)

    with pytest.raises(ValueError, match="2024 H MD-09 is no seat"):
        seats.races_for(2024)


@pytest.mark.parametrize("cycle", [2025, 1970])
def test_a_cycle_the_tables_do_not_cover_is_refused(cycle: int) -> None:
    with pytest.raises(ValueError):
        seats.races_for(cycle)


def test_read_filings_keeps_the_cycles_candidates_only() -> None:
    filings = seats.read_filings(zipped("cn.txt", CN_FIXTURE.read_text()), 2026)

    # The 2028 senator and presidential candidate are standing in a later cycle.
    assert [filing.candidate_id for filing in filings] == [
        "H6MD05101",
        "H6MD09102",
        "H6AK00103",
        "H6DC00104",
        "S6GA00105",
        "S6OH00106",
    ]
    assert filings[1] == Filing("H6MD09102", "H", "MD", "09")


@pytest.mark.parametrize(
    ("cycle", "year", "office", "ici", "standing"),
    [
        (1998, "1998", "H", "C", True),
        (1998, "1997", "S", "C", True),
        # `cn` lists a House member who won in 1998 under their 2000 registration (NEU-2283).
        (1998, "2000", "H", "I", True),
        (1998, " 2000 ", "H", "I", True),
        (1998, "2000", "H", "C", False),
        (1998, "2000", "H", "O", False),
        # A senator whose seat isn't up.
        (1998, "2000", "S", "I", False),
        (1998, "2002", "H", "I", False),
        # A census-year cycle's `cn` still numbers next-election filings from its own map
        # (NEU-2287: none of 1990–2020's 15 moved district from the previous cycle's).
        (1990, "1992", "H", "I", True),
        (2000, "2002", "H", "I", True),
        # A member registered for the odd year after this cycle's election (2000 MS-05, 2001).
        (2000, "2001", "H", "I", True),
        (1982, "1983", "H", "I", True),
        (2000, "2001", "H", "C", False),
        (2000, "2001", "S", "I", False),
    ],
)
def test_a_filing_stands_for_its_cycle_or_as_the_house_incumbent_for_the_next(
    cycle: int, year: str, office: str, ici: str, standing: bool
) -> None:
    assert seats.stands(cycle, year=year, office=office, incumbent_challenger_open=ici) is standing


def test_only_a_filing_for_no_seat_is_unmatched() -> None:
    races = seats.races_for(2026)
    filings = [
        Filing("H6MD05101", "H", "MD", "05"),
        Filing("H6MD09102", "H", "MD", "09"),
        # An unpadded district is still district 5; a blank Senate one is still `00`.
        Filing("H6MD05109", "H", "MD", "5"),
        Filing("S6OH00106", "S", "OH", ""),
        # 2026 elects class 2, which Maryland is not in, and has no presidential race.
        Filing("S6MD00110", "S", "MD", "00"),
        Filing("P60000111", "P", "US", "00"),
    ]

    assert [f.candidate_id for f in seats.unmatched(filings, races)] == [
        "H6MD09102",
        "S6MD00110",
        "P60000111",
    ]


def test_a_house_filing_in_an_at_large_state_stands_in_its_seat_whatever_district_it_names() -> (
    None
):
    races = seats.races_for(2026)
    filings = [
        # `cn` files the Northern Mariana Islands' 2026 delegate candidates under `01` (NEU-2324).
        Filing("H6MP01027", "H", "MP", "01"),
        Filing("H4MP00030", "H", "MP", "00"),
        # Maryland has eight districts: a `01` filing stands in MD-01, and a `00` one in none.
        Filing("H6MD01031", "H", "MD", "01"),
        Filing("H6MD00032", "H", "MD", "00"),
        # Puerto Rico's resident commissioner is up only in presidential cycles.
        Filing("H6PR01033", "H", "PR", "01"),
    ]

    assert [f.candidate_id for f in seats.unmatched(filings, races)] == [
        "H6MD00032",
        "H6PR01033",
    ]


# FEC's election results for the first cycle on each map since the 1980 census's, which
# `house_districts.csv` cites by spreadsheet row (NEU-2293) or, for 1982's and 1992's, which are
# PDF only, by page (NEU-2294).
RESULTS_FILES = {
    1982: "federalelections82.pdf",
    1992: "federalelections92.pdf",
    2002: "2002fedresults.xls",
    2012: "2012congresults.xls",
    2022: "federalelections2022.xlsx",
}
SOURCE = re.compile(r"(?P<file>\S+) (?P<unit>row|page) (?P<at>\d+)")


def test_each_house_district_correction_moves_a_filing_to_a_seat_up_that_cycle() -> None:
    rows = seats._read("house_districts.csv")  # pyright: ignore[reportPrivateUsage]
    house = {
        cycle: {race.seat for race in seats.races_for(cycle) if race.office == "H"}
        for cycle in RESULTS_FILES
    }

    assert len({(row["cycle"], row["candidate_id"]) for row in rows}) == len(rows)
    for row in rows:
        cycle = int(row["cycle"])
        source = SOURCE.fullmatch(row["source"])
        assert source is not None and source["file"] == RESULTS_FILES.get(cycle), row
        assert source["unit"] == ("page" if source["file"].endswith(".pdf") else "row"), row
        assert row["candidate_id"].startswith("H"), row
        assert row["district"] != row["cn_district"], row
        assert ("H", row["state"], row["district"]) in house[cycle], row


def test_read_filings_gives_a_corrected_house_filing_the_district_it_ran_in() -> None:
    # 2012's `cn` files Michael Grimm, who ran in NY-11 that year, under the old map's NY-13.
    cn = (
        "H0NY13074|GRIMM, MICHAEL|REP|2012|NY|H|13|I|C|C00470807|1 MAIN ST||SI|NY|10301\n"
        "H2NY13990|ROE, ANN|DEM|2012|NY|H|13|C|C|C00900009|2 MAIN ST||NEW YORK|NY|10027\n"
    )

    filings = seats.read_filings(zipped("cn.txt", cn), 2012)

    assert filings == [
        Filing("H0NY13074", "H", "NY", "11"),
        Filing("H2NY13990", "H", "NY", "13"),
    ]


# The election results each special's `special_candidates.csv` rows cite (NEU-2319, NEU-2608):
# a workbook's row; a PDF publication's page (1986, 1992, 1994, which give no FEC ids); or, where
# no publication lists the special, the cycle's candidate summary and its special-election result
# (1992 ND, 1994 TX held in 1993, 1996 OR). The specials no FEC results file lists cite the
# state's own results (NEU-2611): the row of Wilkes University's transcription of the
# Pennsylvania Manual's return for 1991 PA, Massachusetts'
# election statistics' election id for 2013 MA, New Jersey's PDFs' page for 2013 NJ, and
# California's Statement of Vote's page for 1992 CA's special primary. 2024 has no compiled
# results yet, only the general-election ballots.
NJ_2013_RESULTS_FILES = {
    "2013-official-special-primary-results-us-senate.pdf",
    "2013-official-special-general-results-us-senate-1028.pdf",
}
SPECIAL_RESULTS_FILES = {
    (1986, "NC"): {"federalelections86.pdf"},
    (1992, "CA"): {"federalelections92.pdf", "sov-complete.pdf"},
    (1992, "ND"): {"weball92.zip"},
    (1992, "PA"): {"PaSen1991.html"},
    (1994, "TN"): {"federalelections94.pdf"},
    (1994, "TX"): {"weball94.zip"},
    (1996, "KS"): {"FederalElections96_1996Senate.xlsx"},
    (1996, "OR"): {"weball96.zip"},
    (2008, "MS"): {"2008congresults.xls"},
    (2008, "WY"): {"2008congresults.xls"},
    (2010, "IL"): {"results10.xls"},
    (2010, "NY"): {"results10.xls"},
    (2014, "MA"): {"electionstats.state.ma.us"},
    (2014, "NJ"): NJ_2013_RESULTS_FILES,
    (2014, "OK"): {"results14.xls"},
    (2014, "SC"): {"results14.xls"},
    **{(2018, state): {"federalelections2018.xlsx"} for state in ("MN", "MS")},
    (2020, "GA"): {"federalelections2020.xlsx"},
    **{(2022, state): {"federalelections2022.xlsx"} for state in ("CA", "OK")},
    **{(2024, state): {"2024congressgecands.xlsx"} for state in ("CA", "NE")},
}
SPECIAL_NOTE = re.compile(
    r"[^:]+, [^:]+: (?P<file>\S+)"
    r" ((sheet '[^']+' )?row \d+|page \d+|election \d+|SPEC_ELECTION=[WLR])"
)


def specials_beside_a_regular_race() -> set[tuple[int, str, str]]:
    cycles = {int(row["cycle"]) for row in seats._read("specials.csv")}  # pyright: ignore[reportPrivateUsage]
    found: set[tuple[int, str, str]] = set()
    for cycle in cycles:
        races = seats.races_for(cycle)
        regular = {race.seat for race in races if not race.is_special}
        found |= {
            (cycle, race.office, race.state)
            for race in races
            if race.is_special and race.seat in regular
        }
    return found


def test_each_special_candidate_row_names_a_senate_filing_of_a_special_beside_a_regular_race() -> (
    None
):
    rows = seats._read("special_candidates.csv")  # pyright: ignore[reportPrivateUsage]
    beside = specials_beside_a_regular_race()

    assert len({(row["cycle"], row["candidate_id"]) for row in rows}) == len(rows)
    for row in rows:
        cycle = int(row["cycle"])
        assert (cycle, row["office"], row["state"]) in beside, row
        assert row["office"] == "S" and row["candidate_id"].startswith("S"), row
        assert row["candidate_id"][2:4] == row["state"], row
        assert row["race"] in {"special", "regular"}, row
        note = SPECIAL_NOTE.fullmatch(row["note"])
        assert note is not None, row
        assert note["file"] in SPECIAL_RESULTS_FILES.get((cycle, row["state"]), set()), row
    # Every special held beside a regular race has its filings listed: 2018 MN and MS, 2020 GA,
    # 2022 CA and OK, 2024 CA and NE, the 13 of 1986–2014 FEC's results list (NEU-2608) and the
    # 3 they don't (NEU-2611).
    assert {(int(row["cycle"]), row["office"], row["state"]) for row in rows} == beside
    assert len(beside) == 23


# FEC's candidate summary (`weball<yy>.zip`) result columns each `senate_filings.csv` row cites
# (NEU-2607): `SPEC_ELECTION`, `PRIM_ELECTION`, `RUN_ELECTION`, `GEN_ELECTION`, as W, L or R. A
# filing the summary gives no result cites the special's results that list it, as its
# `special_candidates.csv` row does (NEU-2611: Wofford, 1991 PA's winner, filed for 1994).
SENATE_FILING_SOURCE = re.compile(
    r"weball(?P<yy>\d\d)\.zip(?P<results>( (SPEC|PRIM|RUN|GEN)_ELECTION=[WLR])+)"
)


def test_each_senate_filing_row_names_a_filing_cn_files_outside_a_cycle_its_seat_is_up() -> None:
    rows = seats._read("senate_filings.csv")  # pyright: ignore[reportPrivateUsage]
    special_notes = {
        (row["cycle"], row["candidate_id"]): row["note"]
        for row in seats._read("special_candidates.csv")  # pyright: ignore[reportPrivateUsage]
    }
    senate = {
        cycle: {race.state for race in seats.races_for(cycle) if race.office == "S"}
        for cycle in {int(row["cycle"]) for row in rows}
    }

    assert len({(row["cycle"], row["candidate_id"]) for row in rows}) == len(rows)
    for row in rows:
        cycle = int(row["cycle"])
        assert row["candidate_id"].startswith("S"), row
        assert row["candidate_id"][2:4] == row["state"], row
        assert row["state"] in senate[cycle], row
        # A filing `stands` already takes needs no row.
        year = row["cn_election_year"]
        assert not seats.stands(cycle, year=year, office="S", incumbent_challenger_open="C"), row
        source = SENATE_FILING_SOURCE.fullmatch(row["source"])
        if source is None:
            note = special_notes.get((row["cycle"], row["candidate_id"]), "")
            assert note.endswith(f": {row['source']}"), row
        else:
            assert source["yy"] == row["cycle"][2:], row


def test_read_filings_stands_a_listed_senate_filing_for_another_year() -> None:
    # 1998's `cn` files Mark Neumann, who lost to Feingold that year, for 2000, as it does Herb
    # Kohl, the senator whose seat was up in 2000. Only Neumann is listed (NEU-2607).
    cn = (
        "S8WI00026|FEINGOLD, RUSSELL D|DEM|1998|WI|S|00|I|C||1 MAIN ST||MIDDLETON|WI|53562\n"
        "S8WI00158|NEUMANN, MARK W|REP|2000|WI|S|00|C|C||2 MAIN ST||JANESVILLE|WI|53545\n"
        "S8WI00034|KOHL, HERBERT H|DEM|2000|WI|S|00|I|C||3 MAIN ST||MILWAUKEE|WI|53202\n"
    )

    filings = seats.read_filings(zipped("cn.txt", cn), 1998)

    assert [filing.candidate_id for filing in filings] == ["S8WI00026", "S8WI00158"]
    assert "S8WI00158" not in seats.senate_filings(2000)


def test_special_candidates_reads_a_cycles_rows() -> None:
    by_id = {row.candidate_id: row for row in seats.special_candidates(2018)}

    assert by_id["S8MN00578"] == seats.SpecialCandidate("S8MN00578", "S", "MN", "special")
    assert "S6MN00267" not in by_id  # Klobuchar, the regular race's
    assert {row.race for row in seats.special_candidates(2022) if row.state == "CA"} == {"regular"}
    assert seats.special_candidates(2016) == []


def test_wofford_stands_in_1992_and_in_pennsylvanias_1991_special() -> None:
    # `cn92` files Wofford, who won Heinz's seat in 1991, for 1994 (NEU-2611). He stands in 1992's
    # races, and in the special rather than the regular race for Specter's seat.
    pennsylvania = {
        row.candidate_id: row.race for row in seats.special_candidates(1992) if row.state == "PA"
    }

    assert "S2PA00083" in seats.senate_filings(1992)
    assert pennsylvania == {"S2PA00083": "special", "S2PA00109": "special"}  # Wofford, Thornburgh
