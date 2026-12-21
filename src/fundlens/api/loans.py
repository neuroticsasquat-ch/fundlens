"""The columns of `gold.committee_loan` a `Loan` response holds (every-FEC-dollar spec §9,
NEU-3154), which the committee and candidate routes both select, and the read of them."""

from typing import Any, LiteralString

from psycopg import Connection
from psycopg.rows import TupleRow, dict_row

# Qualified, so a route joining another table reads them from the loan.
LOAN_COLUMNS = ", ".join(
    f"committee_loan.{column}"
    for column in (
        "lender_name",
        "lender_entity_type",
        "lender_committee_id",
        "lender_candidate_id",
        "is_candidate_loan",
        "original_amount",
        "balance",
        "balance_as_of",
        "incurred_date",
        "due_date",
        "interest_rate",
        "is_secured",
        "collateral",
        "guarantors",
    )
)


def read_loans(
    conn: Connection[TupleRow], query: LiteralString, params: tuple[Any, ...]
) -> list[dict[str, Any]]:
    """`query`'s rows, none while the live gold has no `committee_loan` yet: the API deploys with
    this change before a load and publish put the table live, and a page without its loans is
    right until then, where a missing table would be a 500 on every committee and candidate page
    (NEU-3154)."""
    row = conn.execute("SELECT to_regclass('gold.committee_loan')").fetchone()
    if row is None or row[0] is None:
        return []
    return conn.cursor(row_factory=dict_row).execute(query, params).fetchall()
