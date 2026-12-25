"""The gold models and checks that keep one jurisdiction's money out of another's rows (state
foundation spec §3.4, NEU-3121), over hand-made silver."""

from decimal import Decimal
from pathlib import Path

import duckdb

from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"


def run_model(con: duckdb.DuckDBPyConnection, model: str) -> None:
    con.execute(render(SQL / "gold" / f"{model}.sql", {}))


def test_the_cycle_total_check_fails_on_a_federal_row_holding_a_states_money() -> None:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(
            "CREATE TABLE silver.contribution AS SELECT * FROM (VALUES"
            " ('US', 2024, 100), ('MA', 2024, 7)"
            ") AS t(jurisdiction, cycle, amount)"
        )
        # The federal row totals both; the state's own is right.
        con.execute(
            "CREATE TABLE cycle AS SELECT * FROM (VALUES"
            " ('US', 2024, 2, 107), ('MA', 2024, 1, 7)"
            ") AS t(jurisdiction, cycle, contribution_count, total_amount)"
        )

        failing = con.execute(render(SQL / "checks" / "gold_cycle_total.sql", {})).fetchall()

        assert failing == [("US", 2024, 2, 107, 1, 100)]


def test_a_donors_cycle_is_split_by_jurisdiction() -> None:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(
            "CREATE TABLE silver.contributor AS SELECT 'K' AS contributor_key, '02108' AS zip5"
        )
        columns = (
            "jurisdiction, cycle, donor_id, contributor_key, contributor_name,"
            " contributor_employer, contributor_occupation, contributor_city, contributor_state"
        )
        row = "1, 'K', 'DOE, JANE', 'ACME', 'CLERK', 'BOSTON', 'MA'"
        con.execute(
            f"CREATE TABLE silver.contribution AS SELECT * FROM (VALUES"
            f" ('US', 2024, {row}, 100), ('MA', 2024, {row}, 40)"
            f") AS t({columns}, amount)"
        )
        con.execute(
            f"CREATE TABLE silver.jfc_attribution AS SELECT * FROM (VALUES ('US', 2022, {row}))"
            f" AS t({columns})"
        )

        run_model(con, "10_donor")
        run_model(con, "11_donor_cycle")

        assert con.execute("SELECT * FROM donor_cycle ORDER BY jurisdiction, cycle").fetchall() == [
            (1, "MA", 2024, Decimal("40.00"), 1),
            (1, "US", 2022, Decimal("0.00"), 0),
            (1, "US", 2024, Decimal("100.00"), 1),
        ]


def test_a_payees_cycle_is_split_by_jurisdiction() -> None:
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(
            "CREATE TABLE silver.operating_expenditure AS SELECT *, CAST(NULL AS VARCHAR) AS"
            " candidate_id, NULL AS payee_city, NULL AS payee_state, false AS payee_is_person,"
            " false AS is_in_kind, true AS counted FROM (VALUES"
            " ('US', 2024, 'C1', 'ACME', 'ACME INC', 500), ('MA', 2024, 'MA-1', 'ACME', 'ACME', 30)"
            ") AS t(jurisdiction, cycle, committee_id, payee_key, payee_name, amount)"
        )
        con.execute("CREATE TABLE payee_no_page (payee_key VARCHAR PRIMARY KEY)")
        for model in ("22_payee", "24_payee_cycle"):
            run_model(con, model)

        assert con.execute(
            "SELECT jurisdiction, total, committee_count FROM payee_cycle ORDER BY jurisdiction"
        ).fetchall() == [("MA", Decimal("30.00"), 1), ("US", Decimal("500.00"), 1)]
