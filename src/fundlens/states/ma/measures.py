"""Massachusetts' ballot measures (state foundation spec §7; NEU-3139): the cycle's measures and
the committees on each side, from the API's `ballot_measures` responses. The download files say
neither.

A town's own question is not in the API's list, so is no measure here.
"""

import duckdb

from fundlens.states.base import Inputs
from fundlens.states.ma.catalogue import ballot_measures
from fundlens.states.ma.extract import read_responses


def _create(
    con: duckdb.DuckDBPyConnection, table: str, columns: str, rows: list[tuple[object, ...]]
) -> None:
    con.execute(f"CREATE TABLE {table} ({columns})")
    # DuckDB's executemany refuses an empty list, and most years have no measure.
    if rows:
        marks = ", ".join("?" for _ in rows[0])
        con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)


def register(con: duckdb.DuckDBPyConnection, inputs: Inputs) -> None:
    """`ocpf_measure`, each measure of the cycle; `ocpf_measure_committee`, each committee on a
    side of one; and `ocpf_committee_year`, OCPF's own totals for each of those committees, a row
    per year of the cycle, which a check holds the build's receipts to.

    Raises `BadResponse` when a measure has no number."""
    measures = [
        measure
        for response in read_responses(inputs.store, inputs.cycle, "ballot_measures")
        for measure in ballot_measures(response)
    ]
    _create(
        con,
        "ocpf_measure",
        "ballot_year INTEGER, number INTEGER, title VARCHAR",
        [(measure.year, measure.number, measure.title) for measure in measures],
    )
    _create(
        con,
        "ocpf_measure_committee",
        "number INTEGER, cpf_id VARCHAR, side VARCHAR",
        [
            (measure.number, committee.cpf_id, committee.side)
            for measure in measures
            for committee in measure.committees
        ],
    )
    # The same totals are under every measure a committee is on.
    years = {
        (committee.cpf_id, year.year, year.receipts, year.cash_on_hand)
        for measure in measures
        for committee in measure.committees
        for year in committee.years
        if inputs.cycle - 1 <= year.year <= inputs.cycle
    }
    _create(
        con,
        "ocpf_committee_year",
        "cpf_id VARCHAR, year INTEGER, receipts DECIMAL(14, 2), cash_on_hand DECIMAL(14, 2)",
        sorted(years),
    )
