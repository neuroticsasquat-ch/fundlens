"""A state's ballot measures as gold holds them (state foundation spec §7): the list a cycle gives,
and one measure's page. A committee on several measures is whole in each one's figures, so nothing
here is ever added up across measures."""

from typing import Any

from psycopg import Connection
from psycopg.rows import TupleRow, dict_row

from fundlens.api.schemas import (
    BallotMeasure,
    BallotMeasureCommittee,
    BallotMeasureFacts,
    BallotMeasurePageSide,
    BallotMeasureSide,
    BallotMeasureSummary,
    BallotMeasureTopDonor,
)

COLUMNS = (
    "measure_id, cycle, number, title, election_date,"
    " raised_support, raised_oppose, in_kind_support, in_kind_oppose,"
    " spending_support, spending_oppose, committee_count_support, committee_count_oppose"
)


def read_measures(conn: Connection[TupleRow], state: str, cycle: int) -> list[BallotMeasureSummary]:
    """The state's measures of `cycle`, by number."""
    rows = conn.cursor(row_factory=dict_row).execute(
        f"SELECT {COLUMNS} FROM gold.ballot_measure"
        " WHERE jurisdiction = %s AND cycle = %s ORDER BY number",
        (state, cycle),
    )
    return [
        BallotMeasureSummary(
            support=BallotMeasureSide(**_figures(row, "support")),
            oppose=BallotMeasureSide(**_figures(row, "oppose")),
            **_facts(row),
        )
        for row in rows
    ]


def read_measure(
    conn: Connection[TupleRow], state: str, cycle: int, number: int
) -> BallotMeasure | None:
    """The state's measure `number` of `cycle`, with each side's committees and top donors; None
    when it has none."""
    row = (
        conn.cursor(row_factory=dict_row)
        .execute(
            f"SELECT {COLUMNS} FROM gold.ballot_measure"
            " WHERE jurisdiction = %s AND cycle = %s AND number = %s",
            (state, cycle, number),
        )
        .fetchone()
    )
    if row is None:
        return None
    committees: dict[str, list[BallotMeasureCommittee]] = {"support": [], "oppose": []}
    for committee in conn.cursor(row_factory=dict_row).execute(
        "SELECT side, committee_id, name, raised, in_kind, is_shared"
        " FROM gold.ballot_measure_committee WHERE measure_id = %s"
        " ORDER BY raised DESC NULLS LAST, committee_id",
        (row["measure_id"],),
    ):
        committees[committee.pop("side")].append(BallotMeasureCommittee(**committee))
    # A `contributor` row (a person's gifts with no donor) is left out until the response has the
    # kind, once a load that has such rows is live. Until then one would fail the whole route
    # (NEU-3458).
    top_donors: dict[str, list[BallotMeasureTopDonor]] = {"support": [], "oppose": []}
    for donor in conn.cursor(row_factory=dict_row).execute(
        "SELECT side, rank, kind, donor_id, organization_key, committee_id, name, amount"
        " FROM gold.ballot_measure_top_donor WHERE measure_id = %s AND kind <> 'contributor'"
        " ORDER BY rank",
        (row["measure_id"],),
    ):
        top_donors[donor.pop("side")].append(BallotMeasureTopDonor(**donor))
    support, oppose = (
        BallotMeasurePageSide(
            committees=committees[side], top_donors=top_donors[side], **_figures(row, side)
        )
        for side in ("support", "oppose")
    )
    return BallotMeasure(state=state, support=support, oppose=oppose, **_facts(row))


def _facts(row: dict[str, Any]) -> dict[str, Any]:
    """Which measure `row` is, without either side's figures."""
    return {name: row[name] for name in BallotMeasureFacts.model_fields}


def _figures(row: dict[str, Any], side: str) -> dict[str, Any]:
    """`row`'s figures for `side`."""
    return {name: row[f"{name}_{side}"] for name in BallotMeasureSide.model_fields}
