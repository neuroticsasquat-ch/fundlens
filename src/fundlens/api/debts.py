"""The columns of `gold.committee_debt` a `Debt` response holds (every-FEC-dollar spec §9,
NEU-3155), which the committee route selects, and the read of them."""

from typing import Any, LiteralString

from psycopg import Connection
from psycopg.rows import TupleRow, dict_row

DEBT_COLUMNS = ", ".join(
    f"committee_debt.{column}"
    for column in ("creditor_name", "creditor_entity_type", "purpose", "balance", "balance_as_of")
)


def read_debts(
    conn: Connection[TupleRow], query: LiteralString, params: tuple[Any, ...]
) -> list[dict[str, Any]]:
    """`query`'s rows, none while the live gold has no `committee_debt` yet: the API deploys with
    this change before a load and publish put the table live, and a page without its debts is
    right until then, where a missing table would be a 500 on every committee page (NEU-3155, as
    NEU-3154's loans)."""
    row = conn.execute("SELECT to_regclass('gold.committee_debt')").fetchone()
    if row is None or row[0] is None:
        return []
    return conn.cursor(row_factory=dict_row).execute(query, params).fetchall()
