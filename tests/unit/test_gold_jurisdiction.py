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


def test_a_state_giver_with_no_committee_row_is_in_no_races_list() -> None:
    """A recipient's receipt may name a filer with no report in the cycle, which has no page. A
    federal giver's own filing always has one, so one without is listed, for its check to fail."""
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        con.execute(
            "CREATE TABLE gift_to_candidate AS SELECT * FROM (VALUES"
            " ('MA', 2024, 'MA-1', 'MA-9', 500), ('MA', 2024, 'MA-2', 'MA-9', 900),"
            " ('US', 2024, 'C1', 'H1', 100)"
            ") AS t(jurisdiction, cycle, from_committee_id, candidate_id, amount)"
        )
        con.execute(
            "CREATE TABLE candidate_cycle AS SELECT * FROM (VALUES"
            " (2024, 'MA-9', 'MA-RACE'), (2024, 'H1', 'US-RACE')"
            ") AS t(cycle, candidate_id, race_id)"
        )
        # MA-2 filed in another cycle only.
        con.execute(
            "CREATE TABLE silver.committee AS SELECT * FROM (VALUES"
            " (2024, 'MA-1', 'GIVER'), (2022, 'MA-2', 'GONE')"
            ") AS t(cycle, committee_id, name)"
        )
        con.execute(
            "CREATE TABLE silver.independent_expenditure (race_id VARCHAR, cycle INTEGER,"
            " committee_id VARCHAR, amount DECIMAL(14, 2), kind VARCHAR, support_oppose VARCHAR)"
        )

        run_model(con, "04_race_top_committee")

        assert con.execute("SELECT * FROM race_top_committee ORDER BY race_id").fetchall() == [
            ("MA-RACE", 1, "MA-1", "GIVER", Decimal("500.00"), "contribution"),
            ("US-RACE", 1, "C1", None, Decimal("100.00"), "contribution"),
        ]


def test_the_null_check_fails_on_a_0_not_loaded_and_on_a_null_that_is() -> None:
    held = "true, true, true, true"
    committee = (
        "committee_id, total_from_committees, total_to_candidates, total_returned_by_candidates,"
        " total_from_organizations, ie_total, total_non_contribution_account, total_other_lines,"
        " communication_cost_total, party_coordinated_total"
    )
    outside = (
        "total_committee, ie_support, ie_oppose, total_jfc_transfers, communication_cost_support,"
        " communication_cost_oppose, party_coordinated"
    )
    with duckdb.connect() as con:
        con.execute("CREATE SCHEMA silver")
        # Massachusetts holds gifts between committees and organizations' money, and no spending.
        con.execute(
            f"CREATE TABLE money_held AS SELECT * FROM (VALUES"
            f" ('US', 2024, {held}), ('MA', 2024, false, true, true, false)"
            f") AS t(jurisdiction, cycle, is_federal, has_transfers, has_organizations,"
            f" has_independent)"
        )
        con.execute(
            "CREATE TABLE silver.committee AS SELECT * FROM (VALUES"
            " ('US', 2024, 'C1'), ('MA', 2024, 'MA-1'), ('MA', 2024, 'MA-2')"
            ") AS t(jurisdiction, cycle, committee_id)"
        )
        con.execute(
            "CREATE TABLE silver.candidate AS SELECT * FROM (VALUES"
            " ('US', 2024, 'H1'), ('MA', 2024, 'MA-1')) AS t(jurisdiction, cycle, candidate_id)"
        )
        con.execute(
            f"CREATE TABLE committee_cycle AS SELECT 2024 AS cycle, * FROM (VALUES"
            f" ('C1', 0, 0, 0, 0, 0, 0, 0, 0, NULL),"
            f" ('MA-1', 0, 0, 0, 0, NULL, NULL, NULL, NULL, NULL),"
            f" ('MA-2', NULL, 0, 0, 0, 0, NULL, NULL, NULL, NULL)"
            f") AS t({committee})"
        )
        con.execute(
            f"CREATE TABLE candidate_cycle AS SELECT 2024 AS cycle, * FROM (VALUES"
            f" ('H1', 0, 0, 0, 0, 0, 0, 0), ('MA-1', 0, NULL, NULL, 0, NULL, NULL, NULL)"
            f") AS t(candidate_id, {outside})"
        )
        con.execute(
            f"CREATE TABLE race AS SELECT 2024 AS cycle, * FROM (VALUES"
            f" ('MA', 'MA-RACE', 0, NULL, NULL, NULL, NULL, NULL, 0)"
            f") AS t(jurisdiction, race_id, {outside})"
        )

        failing = con.execute(render(SQL / "checks" / "gold_state_money_null.sql", {})).fetchall()

        assert sorted((table, id_, name) for table, id_, _, name, _ in failing) == [
            ("candidate_cycle", "MA-1", "total_jfc_transfers"),
            ("committee_cycle", "C1", "party_coordinated_total"),
            ("committee_cycle", "MA-2", "ie_total"),
            ("committee_cycle", "MA-2", "total_from_committees"),
            ("race", "MA-RACE", "party_coordinated"),
        ]
