"""The states fundlens has a package for (state foundation spec §3.3).

A state is a package `fundlens.states.<st>` and a folder `sql/silver/<st>/`, whose models write the
canonical silver tables, listed in `STATES`. It may add checks of its own in `sql/checks/<st>/`.
There is no plugin system: the interface is the silver schema and the shared schema checks. No
state has a package yet.

The commands that take `--jurisdiction` find a state here, and refuse one that is not listed.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import duckdb

from fundlens import paths
from fundlens.r2 import R2


@dataclass(frozen=True)
class Inputs:
    """What a state registers its inputs from, for one cycle's transform."""

    store: R2
    cycle: int
    data_dir: Path
    # A directory of the run's own, removed after it.
    work: Path


@dataclass(frozen=True)
class State:
    """One state's package, as the pipeline sees it."""

    # Its postal code, `MA`: its jurisdiction, and its folders under `sql/` in lower case.
    code: str
    # Creates what its silver models read, views or tables over its bronze, on the transform's
    # connection.
    register: Callable[[duckdb.DuckDBPyConnection, Inputs], None]

    def __post_init__(self) -> None:
        paths.check_jurisdiction(self.code)
        if self.code == paths.FEDERAL:
            raise ValueError(f"{paths.FEDERAL} is federal, not a state")


# Each state by its code.
STATES: dict[str, State] = {}
