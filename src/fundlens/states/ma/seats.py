"""Massachusetts' races (state foundation spec §6, ADR-0016; NEU-3126).

Three kinds, and a filing makes none of them:

- **Regular**: the seats the state itself elects, on the cycle's vendored map
  (`maps.districts`). The state constitution sets the terms: the six statewide offices every
  fourth year, and the Governor's Council, Senate and House every second (Amendments, Art. LXIV as
  Art. LXXXII, ratified 1964-11-03, replaced it).
  `docs/measurements/massachusetts-seats-2024-2026.md` cites each count and map.
- **Special**: each election on OCPF's `special_elections` list, under the cycle its general
  election falls in. It fills a seat last elected in an earlier cycle, so its district is on the
  map of the cycle before: January 2022's was for a Senate seat 2022's own map does not have.
- **Local**: every other office (`CONTEXT.md`, Local race), only where a ballot flag names the
  office and district in either year of the cycle.

A special is often held beside the regular election for the same seat, and one account's money
cannot be split between them. OCPF lists who ran in a special, but does not say which legislators
ran in the regular race, so `special_and_regular_candidates.csv` (cycle, cpf_id, ocpf_office,
district, source) lists those who did both. They stand in the regular race, as a federal candidate
in both does (NEU-2319). The default is not the federal one, where a filing needs a row to stand in
the special: here everyone a special lists stands in it unless they have a row. `source` is the
regular election, a primary or the general, that lists them: its id at `electionstats.state.ma.us`.
The file is kept by hand and nothing checks it, so the regular race lacks a special candidate who
files for it until they have a row (`docs/runbooks/weekly.md`, *A Massachusetts special election*).
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

import duckdb

from fundlens.states.base import Inputs
from fundlens.states.ma.catalogue import ApiFile, files
from fundlens.states.ma.extract import JURISDICTION, newest_bronze
from fundlens.states.ma.maps import District, districts, offices, read
from fundlens.transform.seats import RACE_COLUMNS

# How many years apart each office the state itself elects is up, by OCPF's name for it.
_TERM_YEARS = {"Statewide": 4, "Governor's Council": 2, "Senate": 2, "House": 2}
# A year all of them were up.
_ALL_UP = 2022

_OFFICE_SLUGS = {"H": "house", "S": "senate"}


@dataclass(frozen=True)
class Seat:
    """An office and district as OCPF names them."""

    # A key of `offices.csv`.
    ocpf_office: str
    district: str


@dataclass(frozen=True)
class BallotFlag:
    """One filer OCPF marks as on the ballot, and for what."""

    cpf_id: str
    seat: Seat


@dataclass(frozen=True)
class SpecialElection:
    seat: Seat
    # The CPF ID of each candidate OCPF lists in it.
    candidates: tuple[str, ...]


@dataclass(frozen=True)
class Race:
    cycle: int
    district: District
    is_special: bool = False

    @property
    def office(self) -> str:
        return offices()[self.district.ocpf_office]

    @property
    def race_id(self) -> str:
        race_id = f"{JURISDICTION}-{self.cycle}-{self.office}-{self.district.code}"
        return f"{race_id}-special" if self.is_special else race_id

    @property
    def slug(self) -> str:
        """The path of the race's page: `ma/2024/house/3rd-suffolk`."""
        office = _OFFICE_SLUGS.get(self.office, self.office.replace("_", "-"))
        named = self.district.name.lower().replace("&", "and")
        place = re.sub(r"[^a-z0-9]+", "-", named).strip("-")
        special = "-special" if self.is_special else ""
        return f"{JURISDICTION.lower()}/{self.cycle}/{office}/{place}{special}"


def regular_races(cycle: int) -> list[Race]:
    """The seats the state itself elects in `cycle`."""
    return [
        Race(cycle, district)
        for district in districts(cycle)
        if (years := _TERM_YEARS.get(district.ocpf_office)) and (cycle - _ALL_UP) % years == 0
    ]


def _find(seat: Seat, cycle: int, listed: str) -> District:
    for district in districts(cycle):
        if (district.ocpf_office, district.code) == (seat.ocpf_office, seat.district):
            return district
    raise ValueError(
        f"{listed} names {seat.ocpf_office} {seat.district}, not on Massachusetts' {cycle} map"
    )


def special_races(cycle: int, specials: Iterable[SpecialElection]) -> list[Race]:
    """The races of `specials`. Raises `ValueError` for a seat no vendored map has, or one listed
    twice."""
    seats = [special.seat for special in specials]
    if len(seats) != len(set(seats)):
        raise ValueError(f"special_elections lists a {cycle} special twice")
    return [
        Race(cycle, _find(seat, cycle - 2, "special_elections"), is_special=True) for seat in seats
    ]


def local_races(cycle: int, flags: Iterable[BallotFlag]) -> list[Race]:
    """A race for each office outside the calendar, and district, that `flags` names. Raises
    `ValueError` for one the vendored map lacks."""
    seats = {flag.seat for flag in flags if flag.seat.ocpf_office not in _TERM_YEARS}
    return [Race(cycle, _find(seat, cycle, "a ballot flag")) for seat in seats]


def races_for(
    cycle: int, specials: Sequence[SpecialElection], flags: Sequence[BallotFlag]
) -> list[Race]:
    """Every race of `cycle`, by id."""
    races = [
        *regular_races(cycle),
        *special_races(cycle, specials),
        *local_races(cycle, flags),
    ]
    return sorted(races, key=lambda race: race.race_id)


def special_candidates(cycle: int, specials: Iterable[SpecialElection]) -> list[tuple[str, Seat]]:
    """The CPF ID of each candidate who stands in a special, and its seat: all it lists but those
    who ran in the regular race for it too."""
    in_both = {
        (row["cpf_id"], Seat(row["ocpf_office"], row["district"]))
        for row in read("special_and_regular_candidates.csv")
        if int(row["cycle"]) == cycle
    }
    listed = {(cpf_id, special.seat) for special in specials for cpf_id in special.candidates}
    return sorted(listed - in_both, key=lambda stands: stands[0])


def _records(inputs: Inputs, name: str) -> list[dict[str, object]]:
    """The records of the newest good copy of both years' API responses `<name>_<year>`. OCPF
    answers no flags for a year not begun, so only a year begun must have a copy."""
    this_year = datetime.now(UTC).year
    found: list[dict[str, object]] = []
    for year in (inputs.cycle - 1, inputs.cycle):
        file = f"{name}_{year}"
        key = newest_bronze(inputs.store, inputs.cycle, file)
        if key is None:
            if year > this_year:
                continue
            raise FileNotFoundError(
                f"no {file} in {JURISDICTION} {inputs.cycle}'s bronze: run extract first"
            )
        # Its shape was checked before it was kept (`catalogue`): a list, bare or under `reports`.
        response: object = json.loads(inputs.store.get(key))
        if isinstance(response, dict):
            response = cast(dict[str, object], response)["reports"]
        found += cast(list[dict[str, object]], response)
    return found


def _flags(inputs: Inputs) -> list[BallotFlag]:
    lists = {
        file.name.rpartition("_")[0]
        for file in files(inputs.cycle, inputs.cycle)
        if isinstance(file, ApiFile) and file.name.startswith("ballot_flags_")
    }
    return [
        BallotFlag(
            str(record["cpfId"]),
            # `Register of Deeds, Bristol County - Northern District`: no office has a comma.
            Seat(str(record["officeSought"]).partition(", ")[0], str(record["districtCodeSought"])),
        )
        for name in sorted(lists)
        for record in _records(inputs, name)
    ]


def _specials(inputs: Inputs) -> list[SpecialElection]:
    return [
        SpecialElection(
            Seat(str(record["office"]), str(record["districtCode"])),
            tuple(
                str(candidate["cpfId"])
                for candidate in cast(list[dict[str, object]], record["candidates"])
            ),
        )
        for record in _records(inputs, "special_elections")
    ]


def register(con: duckdb.DuckDBPyConnection, inputs: Inputs) -> None:
    """`race`, the cycle's races in the silver columns; and by CPF ID, office and district, the
    filers OCPF marks as on the ballot (`ballot_flag`) and those who stand in a special
    (`special_candidate`)."""
    flags, specials = _flags(inputs), _specials(inputs)
    con.execute(f"CREATE TABLE race ({RACE_COLUMNS})")
    con.executemany(
        "INSERT INTO race VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                race.race_id,
                race.cycle,
                JURISDICTION,
                race.office,
                JURISDICTION,
                race.district.code,
                race.is_special,
                race.slug,
            )
            for race in races_for(inputs.cycle, specials, flags)
        ],
    )
    filers = {
        "ballot_flag": [(flag.cpf_id, flag.seat) for flag in flags],
        "special_candidate": special_candidates(inputs.cycle, specials),
    }
    for table, named in filers.items():
        con.execute(f"CREATE TABLE {table} (cpf_id VARCHAR, office VARCHAR, district VARCHAR)")
        # A filer can be flagged for one seat in both years of a cycle.
        rows = {(cpf_id, offices()[seat.ocpf_office], seat.district) for cpf_id, seat in named}
        # DuckDB's executemany refuses an empty list.
        if rows:
            con.executemany(f"INSERT INTO {table} VALUES (?, ?, ?)", sorted(rows))
