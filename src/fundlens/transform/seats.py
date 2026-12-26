"""The seat calendar: every seat up in a cycle, the race universe (spec §5.2).

A race exists from the first day of its cycle, before anyone files for it, so races come from
these vendored tables under `fundlens/fec/seats/` and never from filings. A filing that matches
no seat is reported (`--report`) and recorded in `app.unmatched_filing`; it never creates a race.

- `apportionment.csv` (state, seats, first_cycle): House seats per state from each census since
  1970, from the Census Bureau's historical apportionment table. A census's seats first apply to
  the cycle two years after it (the 2020 census to 2022).
- `senate_classes.csv` (state, class): the two Senate classes each state elects, from senate.gov.
- `delegates.csv` (state, first_cycle, term_years): the non-voting House seats. Puerto Rico's
  resident commissioner serves four years, so is up only in presidential cycles.
- `specials.csv` (cycle, office, state, district, note): hand-maintained. It holds the Senate
  specials of 2018 to 2026, and the ten of 1980 to 2016 held in a state with no regular Senate
  race that cycle (NEU-2607: 1983's Washington special, under 1984, then 1990 HI and IN, 1994
  OK, 2000 GA, 2002 MO, 2010 DE, MA and WV, 2014 HI), and the sixteen of 1986 to 2014 held
  beside a regular race: the thirteen FEC's results list (NEU-2608), and 1991 PA, 2013 MA and
  2013 NJ, which no FEC results file lists (NEU-2611). `cn` does not mark a filing as for a
  special, so `--report` catches a missing one only when it is a Senate special in a state with
  no regular race that cycle; a House special, or one beside a regular race, matches the regular
  seat and must be added by hand, with its filings in `special_candidates.csv`.
- `senate_filings.csv` (cycle, candidate_id, state, cn_election_year, source): the Senate filings
  that ran in a cycle's race but that `cn` files for another election year, so `stands` leaves
  them out (NEU-2607: Mark Neumann, `S8WI00158`, Feingold's 1998 opponent, is filed for 2000;
  1986's open-seat winners for 1992; NEU-2611: Harris Wofford, `S2PA00083`, who won 1991's
  Pennsylvania special, is filed for 1994). `source` is the FEC candidate summary (`weball`) of
  the cycle and its result columns for the filing, or, where the summary gives none (Wofford),
  the results its `special_candidates.csv` row cites;
  `docs/measurements/senate-filings-outside-their-cycle.md` says how the rows were chosen, and
  `docs/measurements/senate-specials-beside-regular-races.md` for Wofford's.
- `special_candidates.csv` (cycle, office, state, candidate_id, race, note): the filings the
  election results list in a Senate special held beside a regular race for the same seat
  (NEU-2319, and NEU-2608 and NEU-2611 for 1986–2014). `race` is `special` for a filing that
  stands in the special, and `regular` for one the results list in both races, whose money cannot
  be split, so stands in the regular race: every candidate of 2022's and 2024's California
  specials and of 1986's North Carolina one. `note` is the results name and where the results
  list it: a workbook's row, a PDF publication's page, or the candidate summary's special-election
  result (`weball<yy>.zip SPEC_ELECTION=<W|L|R>`, for 1992 ND, 1994 TX (held 1993) and 1996
  OR). Where FEC's results have no row, the state's own (NEU-2611): the Pennsylvania Manual's
  return as Wilkes University transcribes it (`PaSen1991.html row 1`) for 1991 PA,
  Massachusetts' election statistics (`electionstats.state.ma.us election <id>`) and New
  Jersey's PDFs' page for 2013's, and California's Statement of Vote's page for 1992 CA's special
  primary, whose losers FEC's general-election-only publication leaves out;
  `docs/measurements/senate-specials-beside-regular-races.md` says how the rows were chosen.
- `house_districts.csv` (cycle, candidate_id, state, cn_district, district, source): the House
  filings of a cycle on a new map that `cn` files under a district they did not run in, with the
  district FEC's election results list them in (NEU-2293, NEU-2294). A candidate's `cn` row
  keeps the district of their statement of candidacy, which in the first cycle on a new map is
  often the old map's number (Michael Grimm, NY-11 in 2012, is NY-13 in `cn`, in FEC's per-cycle
  candidate history and in DIME), so only the results tell. `source` is the results file and its
  row, or its page for 1982's and 1992's, which are PDF only;
  `docs/measurements/house-districts-redistricting.md` says how the rows were chosen and which
  were not.

`race_id` and `slug` are the M2 shared contract: `{cycle}-{office}-{state}-{district}[-special]`
and `{cycle}/{house|senate|president}/{STATE}[-{DD}][-special]`.
"""

import csv
import io
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from importlib.resources import files as package_files
from pathlib import Path
from typing import Literal

import duckdb
from psycopg import Connection
from psycopg.rows import TupleRow

from fundlens import paths
from fundlens.fec.files import CATALOGUE
from fundlens.r2 import R2

type Office = Literal["H", "S", "P"]

OFFICE_NAMES: dict[Office, str] = {"H": "house", "S": "senate", "P": "president"}
# The order races are listed and written in.
_OFFICE_ORDER: dict[Office, int] = {"P": 0, "S": 1, "H": 2}

# Federal: the FEC's rules and ids (CONTEXT.md, Jurisdiction).
JURISDICTION = "US"
# The state FEC files a presidential candidate under.
NATIONAL = "US"
# The district of an at-large House seat, a delegate's seat, and every Senate and President seat.
AT_LARGE = "00"

# The first cycle the vendored apportionment covers: the 1970 census's.
FIRST_CYCLE = 1972

# The silver `race` columns, which a state's races take too.
RACE_COLUMNS = (
    "race_id VARCHAR, cycle INTEGER, jurisdiction VARCHAR, office VARCHAR, state VARCHAR,"
    " district VARCHAR, is_special BOOLEAN, slug VARCHAR"
)


@dataclass(frozen=True)
class Race:
    cycle: int
    office: Office
    state: str
    district: str
    is_special: bool = False

    @property
    def seat(self) -> tuple[str, str, str]:
        """What a filing names: (office, state, district)."""
        return (self.office, self.state, self.district)

    @property
    def race_id(self) -> str:
        race_id = f"{self.cycle}-{self.office}-{self.state}-{self.district}"
        return f"{race_id}-special" if self.is_special else race_id

    @property
    def slug(self) -> str:
        # Only a House seat names its district, at-large `00` included.
        place = f"{self.state}-{self.district}" if self.office == "H" else self.state
        special = "-special" if self.is_special else ""
        return f"{self.cycle}/{OFFICE_NAMES[self.office]}/{place}{special}"


@dataclass(frozen=True)
class Filing:
    """One candidate's `cn` row, with the office, state and district as filed."""

    candidate_id: str
    office: str
    state: str
    district: str

    @property
    def seat(self) -> tuple[str, str, str]:
        # FEC pads districts to two digits and files Senate and President as `00`; a blank or
        # unpadded one is read the same way. Anything else is left for the report to show.
        return (self.office, self.state, self.district.strip().zfill(2))


def _read(name: str) -> list[dict[str, str]]:
    text = package_files("fundlens.fec").joinpath("seats", name).read_text()
    return list(csv.DictReader(io.StringIO(text)))


@cache
def _apportionments() -> list[tuple[str, int, int]]:
    return [
        (row["state"], int(row["seats"]), int(row["first_cycle"]))
        for row in _read("apportionment.csv")
    ]


@cache
def _senate_classes() -> dict[str, frozenset[int]]:
    classes: dict[str, set[int]] = {}
    for row in _read("senate_classes.csv"):
        classes.setdefault(row["state"], set()).add(int(row["class"]))
    return {state: frozenset(cls) for state, cls in classes.items()}


@cache
def _delegates() -> list[tuple[str, int, int]]:
    return [
        (row["state"], int(row["first_cycle"]), int(row["term_years"]))
        for row in _read("delegates.csv")
    ]


@cache
def _specials() -> tuple[dict[str, str], ...]:
    return tuple(_read("specials.csv"))


@cache
def house_districts(cycle: int) -> dict[str, str]:
    """The district each House filing `house_districts.csv` corrects in `cycle` ran in, by id."""
    return {
        row["candidate_id"]: row["district"]
        for row in _read("house_districts.csv")
        if int(row["cycle"]) == cycle
    }


@cache
def senate_filings(cycle: int) -> frozenset[str]:
    """The Senate filings `senate_filings.csv` stands in `cycle`'s race for their state, by id."""
    return frozenset(
        row["candidate_id"] for row in _read("senate_filings.csv") if int(row["cycle"]) == cycle
    )


@dataclass(frozen=True)
class SpecialCandidate:
    """A filing the election results list in a Senate special beside a regular race (NEU-2319)."""

    candidate_id: str
    office: str
    state: str
    race: Literal["special", "regular"]


@cache
def special_candidates(cycle: int) -> list[SpecialCandidate]:
    """`special_candidates.csv`'s rows for `cycle`."""
    rows: list[SpecialCandidate] = []
    for row in _read("special_candidates.csv"):
        if int(row["cycle"]) != cycle:
            continue
        race = row["race"]
        if race != "special" and race != "regular":
            raise ValueError(f"special_candidates.csv: {cycle} {row['candidate_id']} race {race}")
        rows.append(SpecialCandidate(row["candidate_id"], row["office"], row["state"], race))
    return rows


def check_cycle(cycle: int) -> None:
    """Raise `ValueError` unless the vendored tables cover `cycle`."""
    if cycle % 2:
        raise ValueError(f"cycle {cycle} is not an even year")
    if cycle < FIRST_CYCLE:
        raise ValueError(f"the seat calendar starts at {FIRST_CYCLE}, not {cycle}")


def house_seats(cycle: int) -> dict[str, int]:
    """Each state's voting House seats under the apportionment in force for `cycle`."""
    check_cycle(cycle)
    in_force: dict[str, tuple[int, int]] = {}
    for state, seats, first_cycle in _apportionments():
        if first_cycle <= cycle and (state not in in_force or first_cycle > in_force[state][1]):
            in_force[state] = (seats, first_cycle)
    return {state: seats for state, (seats, _) in sorted(in_force.items())}


def senate_class(cycle: int) -> int:
    """The Senate class whose regular elections fall in `cycle`."""
    # Class 1 was elected in 2018, class 2 in 2020, class 3 in 2022, and so on every six years.
    return (cycle - 2018) // 2 % 3 + 1


def _districts(seats: int) -> list[str]:
    return [AT_LARGE] if seats == 1 else [f"{n:02d}" for n in range(1, seats + 1)]


def races_for(cycle: int) -> list[Race]:
    """Every race in `cycle`: President, Senate (regular and special), then the House."""
    check_cycle(cycle)
    races: list[Race] = []
    if cycle % 4 == 0:
        races.append(Race(cycle, "P", NATIONAL, AT_LARGE))
    up = senate_class(cycle)
    races += [
        Race(cycle, "S", state, AT_LARGE)
        for state, classes in _senate_classes().items()
        if up in classes
    ]
    for state, seats in house_seats(cycle).items():
        races += [Race(cycle, "H", state, district) for district in _districts(seats)]
    races += [
        Race(cycle, "H", state, AT_LARGE)
        for state, first_cycle, term_years in _delegates()
        if first_cycle <= cycle and cycle % term_years == 0
    ]
    races += _special_races(cycle, {race.seat for race in races})
    return sorted(races, key=lambda r: (_OFFICE_ORDER[r.office], r.state, r.district, r.is_special))


def _special_races(cycle: int, regular: set[tuple[str, str, str]]) -> list[Race]:
    house = {(state, district) for office, state, district in regular if office == "H"}
    specials: list[Race] = []
    for row in _specials():
        if int(row["cycle"]) != cycle:
            continue
        state, district = row["state"], row["district"]
        # A special fills a seat that exists: a Senate seat of a state, or a House district the
        # cycle's apportionment draws. A row naming anything else is a typo in the CSV.
        office: Office
        if row["office"] == "S" and state in _senate_classes() and district == AT_LARGE:
            office = "S"
        elif row["office"] == "H" and (state, district) in house:
            office = "H"
        else:
            raise ValueError(f"specials.csv: {cycle} {row['office']} {state}-{district} is no seat")
        specials.append(Race(cycle, office, state, district, is_special=True))
    ids = [race.race_id for race in specials]
    if len(ids) != len(set(ids)):
        raise ValueError(f"specials.csv: a {cycle} special is listed twice")
    return specials


def load_races(con: duckdb.DuckDBPyConnection, races: Iterable[Race]) -> None:
    """Create the table `race` in `con`, holding `races` in the silver `race` columns."""
    rows = [
        (r.race_id, r.cycle, JURISDICTION, r.office, r.state, r.district, r.is_special, r.slug)
        for r in races
    ]
    con.execute(f"CREATE TABLE race ({RACE_COLUMNS})")
    con.executemany("INSERT INTO race VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)


def write_partition(
    races: Iterable[Race], *, cycle: int, build_id: str, store: R2, data_dir: Path
) -> str:
    """Write the `race` silver partition for one build of `cycle`, locally and to R2; its key."""
    with duckdb.connect() as con:
        load_races(con, races)
        return write_race_table(con, cycle=cycle, build_id=build_id, store=store, data_dir=data_dir)


def write_race_table(
    con: duckdb.DuckDBPyConnection,
    *,
    cycle: int,
    build_id: str,
    store: R2,
    data_dir: Path,
    jurisdiction: str = JURISDICTION,
) -> str:
    """Write `con`'s table `race` as the silver partition of `jurisdiction`'s build of `cycle`,
    locally and to R2; its key."""
    prefix = paths.silver_partition("race", cycle, build_id, jurisdiction)
    key = f"{prefix}/{paths.part(0)}"
    local = paths.local_path(data_dir, key)
    local.parent.mkdir(parents=True, exist_ok=True)
    con.table("race").write_parquet(str(local), compression="zstd")
    store.put(key, local)
    return key


def read_filings(cn_zip: bytes, cycle: int) -> list[Filing]:
    """The candidates in a `cn` zip standing in `cycle`.

    The file for a cycle also lists candidates registered for later cycles (a senator up in four
    years) and earlier ones; only a `CAND_ELECTION_YR` of the cycle's even year, or of the odd year
    before it for a special held then, is a filing for one of its seats. `cn` gives each candidate
    only their latest year, so a House incumbent's filing for the next election, or the odd year
    after this cycle's, stands too (NEU-2283, NEU-2287): the rule `sql/silver/02_candidate.sql`
    joins a filing to its race by. So does a Senate filing `senate_filings.csv` lists for the
    cycle, whatever its year (NEU-2607). A House filing `house_districts.csv` corrects takes the
    district it ran in (NEU-2293), as that file does too.
    """
    columns = CATALOGUE["cn"].header()
    at = {name: columns.index(name) for name in columns}
    with zipfile.ZipFile(io.BytesIO(cn_zip)) as archive:
        [member] = archive.namelist()
        # FEC's bulk text is not UTF-8 throughout; latin-1 decodes any byte.
        with archive.open(member) as raw:
            text = io.TextIOWrapper(raw, encoding="latin-1", newline="")
            # Pipe-delimited and unquoted: a quote in a name is just a character.
            rows = list(csv.reader(text, delimiter="|", quoting=csv.QUOTE_NONE))
    corrected = house_districts(cycle)
    listed = senate_filings(cycle)
    return [
        Filing(
            candidate_id=row[at["CAND_ID"]],
            office=row[at["CAND_OFFICE"]],
            state=row[at["CAND_OFFICE_ST"]],
            district=(
                corrected.get(row[at["CAND_ID"]], row[at["CAND_OFFICE_DISTRICT"]])
                if row[at["CAND_OFFICE"]] == "H"
                else row[at["CAND_OFFICE_DISTRICT"]]
            ),
        )
        for row in rows
        if row
        and (
            stands(
                cycle,
                year=row[at["CAND_ELECTION_YR"]],
                office=row[at["CAND_OFFICE"]],
                incumbent_challenger_open=row[at["CAND_ICI"]],
            )
            or (row[at["CAND_OFFICE"]] == "S" and row[at["CAND_ID"]] in listed)
        )
    ]


def stands(cycle: int, *, year: str, office: str, incumbent_challenger_open: str) -> bool:
    """Whether a `cn` filing for election `year` stands in one of `cycle`'s races.

    A filing for the cycle's even year, or the odd year before it, does. So does a House filing
    marked incumbent for the next election, or for the odd year after this cycle's, since the
    member held the seat after this cycle's election. A census-year cycle is no exception: its
    `cn` still numbers those filings from this cycle's map (NEU-2287).
    """
    year = year.strip()
    if year in {str(cycle - 1), str(cycle)}:
        return True
    return (
        office == "H"
        and year in {str(cycle + 1), str(cycle + 2)}
        and incumbent_challenger_open == "I"
    )


def newest_cn(store: R2, cycle: int) -> bytes:
    """The newest bronze `cn` zip for `cycle`. Raises `FileNotFoundError` when there is none."""
    # Keys end in an ISO download date, so key order is download order.
    keys = sorted(store.list_keys(paths.bronze_dir(cycle, "cn")))
    if not keys:
        raise FileNotFoundError(f"no cn file in bronze for {cycle}")
    return store.get(keys[-1])


def unmatched(filings: Iterable[Filing], races: Iterable[Race]) -> list[Filing]:
    """The filings whose (office, state, district) is no seat in `races`.

    A House filing for a state whose one House seat is at-large stands in it whatever district
    it names: `cn` files some under `01` (NEU-2324), as `sql/silver/02_candidate.sql` reads them.
    """
    races = list(races)
    seats = {race.seat for race in races}
    districts: dict[str, set[str]] = {}
    for race in races:
        if race.office == "H":
            districts.setdefault(race.state, set()).add(race.district)
    at_large = {state for state, drawn in districts.items() if drawn == {AT_LARGE}}

    def seat(filing: Filing) -> tuple[str, str, str]:
        if filing.office == "H" and filing.state in at_large:
            return ("H", filing.state, AT_LARGE)
        return filing.seat

    return [filing for filing in filings if seat(filing) not in seats]


def record_unmatched(
    conn: Connection[TupleRow],
    cycle: int,
    filings: list[Filing],
    *,
    seen_at: datetime,
    jurisdiction: str = JURISDICTION,
) -> None:
    """Make `app.unmatched_filing` hold exactly `filings` for `jurisdiction`'s `cycle`.

    The table has no jurisdiction: a state's candidate ids start `<ST>-`, and no FEC id does.

    A filing already recorded keeps the `seen_at` it was first seen at; one that now matches a
    seat (a special added to the CSV, a district corrected) is removed.
    """
    with conn.transaction():
        conn.execute(
            "DELETE FROM app.unmatched_filing WHERE cycle = %s AND NOT candidate_id = ANY(%s)"
            " AND coalesce(substring(candidate_id FROM '^([A-Z]{2})-'), %s) = %s",
            (cycle, [filing.candidate_id for filing in filings], JURISDICTION, jurisdiction),
        )
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO app.unmatched_filing"
                " (cycle, candidate_id, office, state, district, seen_at)"
                " VALUES (%s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (cycle, candidate_id) DO UPDATE SET office = EXCLUDED.office,"
                " state = EXCLUDED.state, district = EXCLUDED.district",
                [(cycle, f.candidate_id, f.office, f.state, f.district, seen_at) for f in filings],
            )


@dataclass(frozen=True)
class Seats:
    """What `seats` did: the races written, where, and (with `report`) the unmatched filings."""

    races: list[Race]
    key: str
    unmatched: list[Filing] | None


def seats(
    cycle: int,
    store: R2,
    *,
    build_id: str,
    data_dir: Path,
    conn: Connection[TupleRow] | None = None,
) -> Seats:
    """Generate `cycle`'s seat calendar and write its `race` partition.

    With `conn`, also check the cycle's newest bronze `cn` file against the calendar and record
    the filings that match no seat in `app.unmatched_filing`.
    """
    races = races_for(cycle)
    key = write_partition(races, cycle=cycle, build_id=build_id, store=store, data_dir=data_dir)
    if conn is None:
        return Seats(races, key, None)
    filings = unmatched(read_filings(newest_cn(store, cycle), cycle), races)
    record_unmatched(conn, cycle, filings, seen_at=datetime.now(UTC))
    return Seats(races, key, filings)
