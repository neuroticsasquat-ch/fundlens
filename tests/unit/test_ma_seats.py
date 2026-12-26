"""Massachusetts' races from its seat calendar, special elections and ballot flags (state foundation
spec §6, ADR-0016, NEU-3126)."""

from collections import Counter

import pytest

from fundlens.states.ma import seats
from fundlens.states.ma.maps import districts, read
from fundlens.states.ma.seats import BallotFlag, Race, Seat, SpecialElection

BOSTON_COUNCIL = Seat("City Councilor", "5035")


@pytest.mark.parametrize(
    ("cycle", "statewide", "total"), [(2022, 6, 214), (2024, 0, 208), (2026, 6, 214)]
)
def test_the_calendar_is_the_seats_the_state_elects(cycle: int, statewide: int, total: int) -> None:
    offices = Counter(race.office for race in seats.races_for(cycle, [], []))

    assert offices["statewide"] == statewide
    assert (offices["governors_council"], offices["S"], offices["H"]) == (8, 40, 160)
    assert sum(offices.values()) == total


@pytest.mark.parametrize("cycle", [2020, 2024])
def test_no_two_races_share_an_id_or_a_page(cycle: int) -> None:
    races = [
        Race(cycle, district, is_special)
        for district in districts(cycle)
        for is_special in (False, True)
    ]

    assert len({race.race_id for race in races}) == len(races)
    assert len({race.slug for race in races}) == len(races)


def test_a_races_id_and_page_name_its_office_and_place() -> None:
    named = {race.race_id: race.slug for race in seats.races_for(2026, [], [])}

    assert named["MA-2026-H-324"] == "ma/2026/house/2nd-suffolk"
    assert named["MA-2026-S-105"] == "ma/2026/senate/cape-and-islands"
    assert named["MA-2026-governors_council-1101"] == "ma/2026/governors-council/1st-district"
    assert named["MA-2026-statewide-1109"] == "ma/2026/statewide/governor"


def test_a_ballot_flag_makes_one_race_of_a_local_office_and_none_of_the_states_own() -> None:
    flags = [
        BallotFlag("1", BOSTON_COUNCIL),
        BallotFlag("2", BOSTON_COUNCIL),
        BallotFlag("3", Seat("Governor's Council", "1101")),
    ]

    assert [race.race_id for race in seats.local_races(2024, flags)] == [
        "MA-2024-city_council-5035"
    ]


def test_a_flag_for_a_place_the_map_lacks_is_refused() -> None:
    with pytest.raises(ValueError, match="a ballot flag names Mayoral 4999"):
        seats.local_races(2024, [BallotFlag("1", Seat("Mayoral", "4999"))])


def test_a_special_is_for_a_seat_of_the_map_last_elected_on() -> None:
    """January 2022's was for a Senate seat the map 2022 elected on does not have."""
    [race] = seats.special_races(2022, [SpecialElection(Seat("Senate", "148"), ())])

    assert race.slug == "ma/2022/senate/1st-suffolk-and-middlesex-special"
    with pytest.raises(ValueError, match="special_elections names Senate 148"):
        seats.special_races(2024, [SpecialElection(Seat("Senate", "148"), ())])


def test_a_special_listed_twice_is_refused() -> None:
    special = SpecialElection(Seat("House", "349"), ())

    with pytest.raises(ValueError, match="lists a 2024 special twice"):
        seats.special_races(2024, [special, special])


def test_a_special_candidate_who_ran_in_the_regular_race_too_stands_there() -> None:
    """2024's 6th Worcester special had two candidates, and one was on November's ballot too."""
    seat = Seat("House", "349")
    specials = [SpecialElection(seat, ("18670", "18678"))]

    assert seats.special_candidates(2024, specials) == [("18670", seat)]
    # The file is one cycle's.
    assert len(seats.special_candidates(2026, specials)) == 2


def test_every_candidate_listed_in_both_races_is_listed_once_for_a_seat_that_is_up() -> None:
    rows = read("special_and_regular_candidates.csv")

    assert len({(row["cycle"], row["cpf_id"]) for row in rows}) == len(rows)
    for row in rows:
        up = {
            (race.district.ocpf_office, race.district.code)
            for race in seats.regular_races(int(row["cycle"]))
        }
        assert (row["ocpf_office"], row["district"]) in up, row
