"""The columns of `gold.committee_bundler` a `Bundler` response holds (every-FEC-dollar spec §9,
NEU-3156), which the candidate route selects, and the read of them."""

from typing import Any, LiteralString

from psycopg import Connection
from psycopg.rows import TupleRow, dict_row

# Qualified, so a route joining another table reads them from the bundler.
BUNDLER_COLUMNS = ", ".join(
    f"committee_bundler.{column}"
    for column in (
        "bundler_name",
        "bundler_entity_type",
        "city",
        "state",
        "employer",
        "occupation",
        "amount",
        "coverage_start",
        "coverage_end",
    )
)


def read_bundlers(
    conn: Connection[TupleRow], query: LiteralString, params: tuple[Any, ...]
) -> list[dict[str, Any]]:
    """`query`'s rows, none while the live gold has no `committee_bundler` yet: the API deploys
    with this change before a load and publish put the table live, and a page without its
    bundlers is right until then, where a missing table would be a 500 on every candidate page
    (NEU-3156, as NEU-3154's loans)."""
    row = conn.execute("SELECT to_regclass('gold.committee_bundler')").fetchone()
    if row is None or row[0] is None:
        return []
    return conn.cursor(row_factory=dict_row).execute(query, params).fetchall()
