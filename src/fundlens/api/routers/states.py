"""`GET /v1/states`: the states gold holds, each with what is and is not loaded (state foundation
spec §3.4). Empty until a state is live.

Read from `gold.meta.jurisdictions`, the live builds `load` recorded. The row is read whole, as
JSON, so a gold loaded before states, with no such column, lists none.
"""

from datetime import date
from typing import Any, get_args

from fastapi import APIRouter

from fundlens import states
from fundlens.api.deps import Conn
from fundlens.api.schemas import State, problem_responses

router = APIRouter(prefix="/v1")

KINDS: tuple[states.MoneyKind, ...] = get_args(states.MoneyKind.__value__)


@router.get("/states", responses=problem_responses(503))
def list_states(conn: Conn) -> list[State]:
    """Every state gold holds, by code."""
    row = conn.execute("SELECT to_jsonb(meta) FROM gold.meta AS meta").fetchone()
    jurisdictions: dict[str, dict[str, Any]] = (
        {} if row is None else row[0].get("jurisdictions", {})
    )
    return [_state(code, cycles) for code, cycles in sorted(jurisdictions.items())]


def _state(code: str, cycles: dict[str, Any]) -> State:
    """`code`'s coverage from its live builds: a kind is loaded only when every cycle's build
    holds its table, so a cycle still to be rebuilt is never claimed."""
    state = states.STATES[code]
    offered: list[states.MoneyKind] = [kind for kind in KINDS if kind in state.kinds]
    held: list[set[str]] = [set(c["tables"]) for c in cycles.values()]
    loaded: list[states.MoneyKind] = [k for k in offered if all(k in tables for tables in held)]
    dates = [date.fromisoformat(d) for c in cycles.values() for d in c["source_dates"].values()]
    return State(
        code=code,
        name=state.name,
        cycles=sorted(map(int, cycles), reverse=True),
        loaded=loaded,
        not_loaded=[kind for kind in offered if kind not in loaded],
        source_date=max(dates, default=None),
    )
