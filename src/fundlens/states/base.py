"""What the pipeline sees of a state's package (state foundation spec §3.3).

Apart from `fundlens.states`, which lists the states, so that a state's modules can import these
without importing the list they are in.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import duckdb

from fundlens import paths
from fundlens.heartbeat import JobFamily
from fundlens.r2 import R2
from fundlens.settings import Settings

# The kinds of money a state's regulator may publish, each named for the silver table that holds
# it, a ballot measure's sides among them: what `/v1/states` says is loaded and not loaded (state
# foundation spec §3.4, §5, §7). No build holds `ballot_measure` yet.
type MoneyKind = Literal[
    "contribution",
    "committee_transfer",
    "organization_receipt",
    "ballot_measure",
    "operating_expenditure",
    "independent_expenditure",
    "electioneering_communication",
]


@dataclass(frozen=True)
class Inputs:
    """What a state registers its inputs from, for one cycle's transform."""

    store: R2
    cycle: int
    data_dir: Path
    # A directory of the run's own, removed after it.
    work: Path


@dataclass(frozen=True)
class Extracted:
    """One file of a state's catalogue after `extract`."""

    file: str
    # The bronze object a transform reads: the newest good one. None when a response was not kept
    # and bronze holds no earlier copy.
    key: str | None
    downloaded: bool
    # The records of what was downloaded: of each member of a zip, or of a response.
    rows: Mapping[str, int] = field(default_factory=dict[str, int])
    # Why an API response was not kept (spec §4). A bulk file that fails raises instead.
    problem: str | None = None


class BadCycle(ValueError):
    """A cycle the state does not extract."""


class Extract(Protocol):
    """A state's extract step: every file of its catalogue for one cycle, into bronze."""

    def __call__(
        self, cycle: int, store: R2, *, build_id: str, data_dir: Path, settings: Settings
    ) -> list[Extracted]: ...


@dataclass(frozen=True)
class State:
    """One state's package, as the pipeline sees it. A step the package does not have yet is
    None, and the step's command refuses the state."""

    # Its postal code, `MA`: its jurisdiction, and its folders under `sql/` in lower case.
    code: str
    # `Massachusetts`.
    name: str
    # The kinds its regulator publishes: one it does not is absent, not "not loaded" (spec §9).
    kinds: frozenset[MoneyKind]
    # Creates what its silver models read, views or tables over its bronze, on the transform's
    # connection; and `race`, in its silver columns, which `seats` writes.
    register: Callable[[duckdb.DuckDBPyConnection, Inputs], None] | None = None
    extract: Extract | None = None
    # The state threshold (CONTEXT.md) its join check passed at (spec §8, ADR-0017): its donors are
    # resolved at it. None until the check has passed; while None, `resolve` runs only as a trial.
    join_threshold: float | None = None
    # The push monitor the weekly run reports its build to (spec §3.5); None reports to none.
    monitor: JobFamily | None = None

    def __post_init__(self) -> None:
        paths.check_jurisdiction(self.code)
        if self.code == paths.FEDERAL:
            raise ValueError(f"{paths.FEDERAL} is federal, not a state")
