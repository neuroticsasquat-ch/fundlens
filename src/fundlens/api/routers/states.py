"""`GET /v1/states`: the states gold holds, each with what is and is not loaded (state foundation
spec §3.4), and under `/v1/states/{state}` a state's cycles, races and ballot measures. Empty until
a state is live.

What is held is read from `gold.meta.jurisdictions`, the live builds `load` recorded. The row is
read whole, as JSON, so a gold loaded before states, with no such column, lists none.

A state race's path is its slug (`ma/2024/house/3rd-suffolk`) under the state:
`/v1/states/MA/races/2024/house/3rd-suffolk`, a special's `-special` suffix included.
"""

import re
from datetime import date
from itertools import groupby
from typing import Annotated, Any, get_args

from fastapi import APIRouter, HTTPException, Path
from psycopg import Connection
from psycopg.rows import TupleRow, class_row, dict_row

from fundlens import states
from fundlens.api.ballot_measures import read_measure, read_measures
from fundlens.api.deps import Conn
from fundlens.api.routers.cycles import RACE_COLUMNS
from fundlens.api.routers.races import read_race
from fundlens.api.schemas import (
    BallotMeasure,
    CoverageKind,
    State,
    StateCoverage,
    StateCycle,
    StateOfficeRaces,
    StateRace,
    StateRaceSummary,
    problem_responses,
)

router = APIRouter(prefix="/v1")

KINDS: tuple[states.MoneyKind, ...] = get_args(states.MoneyKind.__value__)
# The offices a state itself elects, in a cycle page's order (spec §3.4). Every other is local, and
# follows them.
STATE_OFFICES = ["statewide", "governors_council", "S", "H"]
# A slug's place: `6th-worcester-special` is number 6 of `worcester`, a special.
_PLACE = re.compile(r"(?:(\d+)(?:st|nd|rd|th)-)?(.+?)(?:-special)?")

StateCode = Annotated[
    str, Path(pattern=r"^[A-Z]{2}$", description="The state's code, as `/v1/states` gives it.")
]


@router.get("/states", responses=problem_responses(503))
def list_states(conn: Conn) -> list[State]:
    """Every state gold holds, by code."""
    return [
        State(
            code=code,
            name=states.STATES[code].name,
            cycles=sorted(map(int, cycles), reverse=True),
            **_coverage(conn, code, cycles).model_dump(),
        )
        for code, cycles in sorted(_jurisdictions(conn).items())
    ]


@router.get("/states/{state}/cycles/{cycle}", responses=problem_responses(404, 422, 503))
def get_state_cycle(conn: Conn, state: StateCode, cycle: int) -> StateCycle:
    """The state's totals in one cycle, what that cycle's build does and does not hold, and its
    ballot measures with what was raised and spent on each side."""
    held = _held(conn, state, cycle)
    totals = (
        conn.cursor(row_factory=dict_row)
        .execute(
            "SELECT cycle, race_count, contribution_count, total_amount"
            " FROM gold.cycle WHERE jurisdiction = %s AND cycle = %s",
            (state, cycle),
        )
        .fetchone()
    )
    if totals is None:
        raise HTTPException(404, f"No cycle {cycle} of {state}.")
    return StateCycle(
        state=state,
        ballot_measures=read_measures(conn, state, cycle),
        **totals,
        **_coverage(conn, state, held).model_dump(),
    )


@router.get("/states/{state}/cycles/{cycle}/races", responses=problem_responses(404, 422, 503))
def list_state_races(conn: Conn, state: StateCode, cycle: int) -> list[StateOfficeRaces]:
    """The cycle's races by office: statewide, Governor's Council, Senate and House, then each
    local office by name. An office's races are by place and then number, so a county's districts
    are together; the statewide offices keep their regulator's order."""
    _held(conn, state, cycle)
    races = (
        conn.cursor(row_factory=class_row(StateRaceSummary))
        .execute(
            f"SELECT {RACE_COLUMNS} FROM gold.race WHERE jurisdiction = %s AND cycle = %s",
            (state, cycle),
        )
        .fetchall()
    )
    races.sort(key=_order)
    return [
        StateOfficeRaces(office=office, races=list(its_races))
        for office, its_races in groupby(races, key=lambda race: race.office)
    ]


@router.get(
    "/states/{state}/races/{cycle}/{office}/{place}", responses=problem_responses(404, 422, 503)
)
def get_state_race(
    conn: Conn,
    state: StateCode,
    cycle: int,
    office: Annotated[
        str, Path(pattern=r"^[a-z-]+$", description="`house`, `senate`, `governors-council`, …")
    ],
    place: Annotated[
        str,
        Path(
            pattern=r"^[a-z0-9-]+$",
            description="The district or place: `3rd-suffolk`, and `6th-worcester-special` for a"
            " special race.",
        ),
    ],
) -> StateRace:
    if state not in _jurisdictions(conn):
        raise _no_state(state)
    slug = f"{state.lower()}/{cycle}/{office}/{place}"
    race = read_race(conn, slug, state)
    if race is None:
        raise HTTPException(404, f"No race {slug}.")
    return StateRace(**race)


@router.get("/states/{state}/measures/{cycle}/{number}", responses=problem_responses(404, 422, 503))
def get_state_measure(
    conn: Conn,
    state: StateCode,
    cycle: int,
    number: Annotated[int, Path(description="The measure's number on the ballot.")],
) -> BallotMeasure:
    """A ballot measure, with each side's committees and top donors."""
    if state not in _jurisdictions(conn):
        raise _no_state(state)
    measure = read_measure(conn, state, cycle, number)
    if measure is None:
        raise HTTPException(404, f"No ballot measure {number} of {state} in {cycle}.")
    return measure


def _order(race: StateRaceSummary) -> tuple[int, str, str, int, bool]:
    """Where a race stands in `list_state_races`."""
    is_local = race.office not in STATE_OFFICES
    office = len(STATE_OFFICES) if is_local else STATE_OFFICES.index(race.office)
    if race.office == "statewide":
        # Its districts are its offices, the governor's first; a code is a number in text.
        return office, race.office, race.district.zfill(8), 0, race.is_special
    place = _PLACE.fullmatch(race.slug.rpartition("/")[2])
    # A slug's last segment is never empty.
    assert place is not None
    number, name = place.groups()
    return office, race.office, name, int(number or 0), race.is_special


def _jurisdictions(conn: Connection[TupleRow]) -> dict[str, dict[str, Any]]:
    """Each state gold holds, by code: its cycles' live builds."""
    row = conn.execute("SELECT to_jsonb(meta) FROM gold.meta AS meta").fetchone()
    return {} if row is None else row[0].get("jurisdictions", {})


def _held(conn: Connection[TupleRow], state: str, cycle: int) -> dict[str, Any]:
    """The state's live build of `cycle`, keyed as `gold.meta` keys it; a 404 for a state or a
    cycle gold does not hold."""
    cycles = _jurisdictions(conn).get(state)
    if cycles is None:
        raise _no_state(state)
    if str(cycle) not in cycles:
        raise HTTPException(404, f"No cycle {cycle} of {state}.")
    return {str(cycle): cycles[str(cycle)]}


def _no_state(state: str) -> HTTPException:
    return HTTPException(404, f"No state {state}.")


def _coverage(conn: Connection[TupleRow], code: str, cycles: dict[str, Any]) -> StateCoverage:
    """`code`'s coverage from the live builds `cycles`: a kind is loaded only when every one holds
    its table, so a cycle still to be rebuilt is never claimed. Donors are loaded when every one's
    races have them: until its givers are resolved, a state is in no donor table."""
    offered: list[CoverageKind] = ["donor", *(k for k in KINDS if k in states.STATES[code].kinds)]
    held: list[set[str]] = [set(c["tables"]) for c in cycles.values()]
    every = {int(cycle) for cycle in cycles}
    has_donors = _cycles_with_donors(conn, code) >= every
    loaded: list[CoverageKind] = [
        kind
        for kind in offered
        if (has_donors if kind == "donor" else all(kind in tables for tables in held))
    ]
    dates = [date.fromisoformat(d) for c in cycles.values() for d in c["source_dates"].values()]
    return StateCoverage(
        loaded=loaded,
        not_loaded=[kind for kind in offered if kind not in loaded],
        source_date=max(dates, default=None),
    )


def _cycles_with_donors(conn: Connection[TupleRow], code: str) -> set[int]:
    """The state's cycles with a race that has a top donor."""
    return {
        cycle
        for (cycle,) in conn.execute(
            "SELECT DISTINCT cycle FROM gold.race WHERE jurisdiction = %s AND EXISTS"
            " (SELECT 1 FROM gold.race_top_donor AS top WHERE top.race_id = race.race_id)",
            (code,),
        )
    }
