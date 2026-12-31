"""`fundlens compare-gold`: whether two gold schemas hold the same federal figures (state
foundation spec §3.4), for a change that must not move one.

For each table either schema has, the rows each side holds that the other lacks, one count per
direction of `EXCEPT ALL` over the columns both have. A row is left out only when it is a state's:
its `jurisdiction` column names another than `US`, or one of its race, candidate, committee or
ballot measure ids is a state's (`<ST>-…`, the tables keyed by those ids having no such column).
`donor`, `payee` and the other rows every jurisdiction shares are compared whole, so a state that
adds to them shows there. `meta` is left out: it is a build's own record, of its id, its date and
what it was loaded from.

A hand tool, not to be run across a publish or a rollback: each query commits on its own, so no
lock outlives it, and a swap between two queries changes which builds the names mean. A publish
would also wait on a query reading `gold_prev`, which it drops.
"""

from dataclasses import dataclass

from psycopg import Connection, sql
from psycopg.rows import TupleRow

from fundlens import paths

NOT_COMPARED = frozenset({"meta"})
# The id columns that name one jurisdiction's race, candidate, committee or measure, and a state's
# such id (state foundation spec §3.2). No federal id has a hyphen after two leading letters.
ENTITY_IDS = ("race_id", "candidate_id", "old_candidate_id", "committee_id", "measure_id")
STATE_ID = "^[A-Z]{2}-"


class NoTables(Exception):
    """A schema to compare holds no table but perhaps `meta`: it does not exist, or nothing was
    loaded into it. Two such schemas would otherwise compare equal."""


@dataclass(frozen=True)
class TableComparison:
    table: str
    # The one schema that has the table, or None when both do.
    only_in: str | None = None
    # The rows of each side the other lacks.
    schema_only: int = 0
    against_only: int = 0
    # The columns one side alone has, which nothing compared.
    schema_columns: tuple[str, ...] = ()
    against_columns: tuple[str, ...] = ()

    @property
    def equal(self) -> bool:
        return self.only_in is None and self.schema_only == 0 and self.against_only == 0


def _tables(conn: Connection[TupleRow], schema: str) -> dict[str, list[str]]:
    """Each table of `schema` to compare, with its columns in order."""
    tables: dict[str, list[str]] = {}
    for table, column in conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns"
        " WHERE table_schema = %s ORDER BY table_name, ordinal_position",
        (schema,),
    ):
        if table not in NOT_COMPARED:
            tables.setdefault(table, []).append(column)
    if not tables:
        raise NoTables(f"no tables to compare in schema {schema}")
    return tables


def _rows(schema: str, table: str, columns: list[str], shared: list[str]) -> sql.Composable:
    """The `shared` columns of the table's federal rows; `columns` are all the table's own."""
    query = sql.SQL("SELECT {} FROM {}").format(
        sql.SQL(", ").join(map(sql.Identifier, shared)), sql.Identifier(schema, table)
    )
    # A row of no jurisdiction, or with no id, is nobody's state row, so it is compared, not
    # dropped unseen.
    federal: list[sql.Composable] = [
        sql.SQL("coalesce({} !~ {}, true)").format(sql.Identifier(column), sql.Literal(STATE_ID))
        for column in ENTITY_IDS
        if column in columns
    ]
    if "jurisdiction" in columns:
        federal.append(
            sql.SQL("coalesce(jurisdiction, {us}) = {us}").format(us=sql.Literal(paths.FEDERAL))
        )
    if not federal:
        return query
    return sql.SQL("{} WHERE {}").format(query, sql.SQL(" AND ").join(federal))


def _missing(conn: Connection[TupleRow], rows: sql.Composable, other: sql.Composable) -> int:
    """How many of `rows` `other` lacks, each copy of a row counted."""
    [(count,)] = conn.execute(
        sql.SQL("SELECT count(*) FROM ({} EXCEPT ALL {}) AS missing").format(rows, other)
    ).fetchall()
    return count


def compare(conn: Connection[TupleRow], schema: str, against: str) -> list[TableComparison]:
    """Each table of gold schema `schema` or `against`, by name, compared.

    Raises `NoTables` when either schema holds none.
    """
    tables, others = _tables(conn, schema), _tables(conn, against)
    results: list[TableComparison] = []
    for table in sorted(tables.keys() | others.keys()):
        if table not in others or table not in tables:
            results.append(TableComparison(table, only_in=schema if table in tables else against))
            continue
        columns, other_columns = tables[table], others[table]
        shared = [column for column in columns if column in other_columns]
        rows = _rows(schema, table, columns, shared)
        other = _rows(against, table, other_columns, shared)
        results.append(
            TableComparison(
                table,
                schema_only=_missing(conn, rows, other),
                against_only=_missing(conn, other, rows),
                schema_columns=tuple(c for c in columns if c not in other_columns),
                against_columns=tuple(c for c in other_columns if c not in columns),
            )
        )
    return results
