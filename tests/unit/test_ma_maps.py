"""The maps Massachusetts vendors (state foundation spec §6, NEU-3125)."""

import csv
from collections import Counter
from importlib.resources import files

import pytest

from fundlens.states.ma.inputs import districts


@pytest.mark.parametrize("cycle", [2020, 2022, 2026])
def test_each_map_has_every_seat_the_state_elects(cycle: int) -> None:
    codes = [district.code for district in districts(cycle)]
    offices = Counter(district.ocpf_office for district in districts(cycle))

    assert len(codes) == len(set(codes))
    assert (offices["House"], offices["Senate"]) == (160, 40)
    assert (offices["Governor's Council"], offices["Statewide"]) == (8, 6)


def test_a_cycle_reads_the_map_it_is_elected_on() -> None:
    def names(cycle: int) -> dict[str, str]:
        return {district.code: district.name for district in districts(cycle)}

    # 2021's redistricting: a fourth Berkshire House seat went, and Worcester gained a 19th.
    assert names(2020)["208"] == "4th Berkshire"
    assert "208" not in names(2022)
    assert names(2024)["364"] == "19th Worcester"
    assert "364" not in names(2020)


def test_a_cycle_before_the_first_map_is_refused() -> None:
    with pytest.raises(ValueError, match="no Massachusetts district map for 2010"):
        districts(2010)


def test_every_office_with_a_district_is_one_the_office_map_knows() -> None:
    with files("fundlens.states.ma").joinpath("offices.csv").open(encoding="utf-8") as lines:
        known = {row["ocpf_office"] for row in csv.DictReader(lines)}

    assert {d.ocpf_office for cycle in (2020, 2024) for d in districts(cycle)} <= known
