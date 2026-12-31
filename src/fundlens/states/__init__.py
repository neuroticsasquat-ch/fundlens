"""The states fundlens has a package for (state foundation spec §3.3).

A state is a package `fundlens.states.<st>` and a folder `sql/silver/<st>/`, whose models write the
canonical silver tables, listed in `STATES`. It may add checks of its own in `sql/checks/<st>/`.
There is no plugin system: the interface is the silver schema and the shared schema checks.

The commands that take `--jurisdiction` find a state here, and refuse one that is not listed, or
whose package has no such step yet.
"""

from fundlens.states.base import BadCycle as BadCycle
from fundlens.states.base import Extract as Extract
from fundlens.states.base import Extracted as Extracted
from fundlens.states.base import Inputs as Inputs
from fundlens.states.base import MoneyKind as MoneyKind
from fundlens.states.base import State as State
from fundlens.states.ma.extract import extract as extract_ma
from fundlens.states.ma.inputs import register as register_ma

# Each state by its code.
STATES: dict[str, State] = {
    "MA": State(
        "MA",
        name="Massachusetts",
        # OCPF publishes every kind but communication costs and party coordinated spending, which
        # no state kind names (spec §9).
        kinds=frozenset(
            {
                "contribution",
                "committee_transfer",
                "organization_receipt",
                "ballot_measure",
                "operating_expenditure",
                "independent_expenditure",
                "electioneering_communication",
            }
        ),
        register=register_ma,
        extract=extract_ma,
        # Its 2024 cycle passed the join check at this on 2026-12-31: sample 7083e97ecb34, seed 3
        # (docs/runbooks/massachusetts.md, Log).
        join_threshold=0.95,
        monitor="state_ma",
    ),
}
