"""Massachusetts' vendored offices and districts, beside this module (`inputs.py` says what each
file holds and where it is from)."""

import csv
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files as package_files

VENDORED = package_files("fundlens.states.ma")


def read(name: str) -> list[dict[str, str]]:
    """The rows of one vendored CSV."""
    text = VENDORED.joinpath(name).read_text(encoding="utf-8")
    return list(csv.DictReader(text.splitlines()))


@dataclass(frozen=True)
class District:
    """One of OCPF's district codes on one map."""

    code: str
    # The office's name as OCPF writes it, a key of `offices.csv`.
    ocpf_office: str
    name: str


@cache
def _maps() -> dict[int, tuple[District, ...]]:
    """Every vendored map's districts, by the first cycle elected on it."""
    found: dict[int, list[District]] = {}
    for row in read("districts.csv"):
        district = District(row["code"], row["ocpf_office"], row["name"])
        found.setdefault(int(row["first_cycle"]), []).append(district)
    return {first_cycle: tuple(districts) for first_cycle, districts in found.items()}


def districts(cycle: int) -> tuple[District, ...]:
    """The districts of the map `cycle` is elected on. Raises `ValueError` for a cycle before the
    first map vendored."""
    begun = [first_cycle for first_cycle in _maps() if first_cycle <= cycle]
    if not begun:
        raise ValueError(f"no Massachusetts district map for {cycle}")
    return _maps()[max(begun)]


@cache
def offices() -> Mapping[str, str]:
    """The schema's office by OCPF's name for it: `H` for `House`, `mayor` for `Mayoral`."""
    return {row["ocpf_office"]: row["office"] for row in read("offices.csv") if row["office"]}
