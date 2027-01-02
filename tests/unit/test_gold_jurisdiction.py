"""The gold models and checks that keep one jurisdiction's money out of another's rows (state
foundation spec §3.4, NEU-3121), over hand-made silver."""

import hashlib
from decimal import Decimal
from pathlib import Path
from typing import Any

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


DONOR_LINE = (
    "jurisdiction, cycle, donor_id, contributor_key, contributor_name, contributor_employer,"
    " contributor_occupation, contributor_city, contributor_state"
)


def donor_models(con: duckdb.DuckDBPyConnection, gifts: str, attributions: str) -> None:
    """The donor tables a jurisdiction is split in, over silver of these rows: `DONOR_LINE`'s
    columns, and a gift's amount."""
    con.execute("CREATE SCHEMA silver")
    con.execute("CREATE TABLE silver.contributor AS SELECT 'K' AS contributor_key, '02108' AS zip5")
    con.execute(
        f"CREATE TABLE silver.contribution AS"
        f" SELECT * FROM (VALUES {gifts}) AS t({DONOR_LINE}, amount)"
    )
    con.execute(
        f"CREATE TABLE silver.jfc_attribution AS"
        f" SELECT * FROM (VALUES {attributions}) AS t({DONOR_LINE})"
    )
    for model in ("10_donor", "11_donor_cycle", "16_donor_jurisdiction"):
        run_model(con, model)


def test_a_donors_money_is_split_by_jurisdiction() -> None:
    row = "1, 'K', 'DOE, JANE', 'ACME', 'CLERK', 'BOSTON', 'MA'"
    with duckdb.connect() as con:
        donor_models(
            con,
            f"('US', 2024, {row}, 100), ('US', 2020, {row}, 25), ('MA', 2024, {row}, 40)",
            f"('US', 2022, {row})",
        )

        assert con.execute("SELECT * FROM donor_cycle ORDER BY jurisdiction, cycle").fetchall() == [
            (1, "MA", 2024, Decimal("40.00"), 1),
            (1, "US", 2020, Decimal("25.00"), 1),
            (1, "US", 2022, Decimal("0.00"), 0),
            (1, "US", 2024, Decimal("100.00"), 1),
        ]
        assert con.execute("SELECT * FROM donor_jurisdiction ORDER BY jurisdiction").fetchall() == [
            (1, "MA", Decimal("40.00"), 1),
            (1, "US", Decimal("125.00"), 2),
        ]
        assert con.execute("SELECT total_all_cycles FROM donor").fetchall() == [(Decimal(165),)]


def test_state_giving_renames_no_federal_donor() -> None:
    """The state spelling has more money than either federal one, and gives the more-used federal
    one still more; the employer only the state reports is taken, there being no federal one."""
    with duckdb.connect() as con:
        donor_models(
            con,
            "('US', 2024, 1, 'K', 'DOE, JANE', NULL, 'CLERK', 'BOSTON', 'MA', 100),"
            " ('US', 2024, 1, 'K2', 'DOE, J', NULL, 'CLERK', 'BOSTON', 'MA', 60),"
            " ('MA', 2024, 1, 'K2', 'DOE, J', 'ACME', 'BAKER', 'Boston', 'MA', 900),"
            " ('MA', 2024, 1, 'K3', 'DOE, JAN', 'ACME', 'BAKER', 'Boston', 'MA', 5000),"
            " ('MA', 2024, 2, 'K4', 'ROE, ANN', 'ZENITH', 'COOK', 'Salem', 'MA', 10)",
            "('US', 2022, 1, 'K', 'DOE, JANE', NULL, 'CLERK', 'BOSTON', 'MA')",
        )

        assert con.execute(
            "SELECT display_name, employer, occupation, city FROM donor ORDER BY donor_id"
        ).fetchall() == [
            ("DOE, JANE", "ACME", "CLERK", "BOSTON"),
            ("ROE, ANN", "ZENITH", "COOK", "Salem"),
        ]


def test_the_donor_split_check_fails_on_a_total_its_parts_do_not_add_up_to() -> None:
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE donor AS SELECT * FROM (VALUES (1, 140), (2, 100), (3, 0))"
            " AS t(donor_id, total_all_cycles)"
        )
        # 1 adds up, 2 leaves its state part out, 3 has no split and 4 no donor.
        con.execute(
            "CREATE TABLE donor_jurisdiction AS SELECT * FROM (VALUES"
            " (1, 'US', 100), (1, 'MA', 40), (2, 'US', 60), (4, 'US', 5)"
            ") AS t(donor_id, jurisdiction, amount)"
        )

        failing = con.execute(
            render(SQL / "checks" / "gold_donor_jurisdiction_total.sql", {})
        ).fetchall()

        assert sorted(failing) == [(2, 100, 60), (3, 0, None), (4, None, 5)]


PAYEE_MODELS = (
    "22_payee",
    "23_committee_top_payee",
    "24_payee_cycle",
    "25_payee_top_payer",
    "27_payee_lookup",
)
# ACME is a firm the FEC's filers pay, and a person by far more money in Massachusetts. DOE JANE is
# a person federally and a firm, by more money, in Massachusetts. The other keys are its alone.
FEDERAL_PAYMENTS = (
    "('US', 2022, 'C1', 'ACME', 'ACME INC', NULL, false, 200),"
    " ('US', 2024, 'C1', 'ACME', 'ACME INC', NULL, false, 500),"
    " ('US', 2024, 'C2', 'ACME', 'ACME, INC.', NULL, false, 40),"
    " ('US', 2024, 'C1', 'DOE JANE', 'DOE, JANE', 'ELK', true, 100)"
)
STATE_PAYMENTS = (
    "('MA', 2024, 'MA-1', 'ACME', 'Acme of Boston', 'Boston', true, 9000),"
    " ('MA', 2024, 'MA-2', 'ACME', 'Acme of Boston', 'Boston', true, 30),"
    " ('MA', 2024, 'MA-1', 'DOE JANE', 'Jane Doe', 'Salem', false, 8000),"
    " ('MA', 2024, 'MA-1', 'PRINTER', 'Printer LLC', 'Lynn', false, 70),"
    " ('MA', 2024, 'MA-1', 'SAM SAMPLE', 'Sam Sample', 'Lynn', true, 20)"
)


def payee_models(con: duckdb.DuckDBPyConnection, payments: str) -> None:
    """The payee tables over silver of these counted payments."""
    con.execute("CREATE SCHEMA silver")
    con.execute(
        "CREATE TABLE silver.operating_expenditure AS SELECT *, CAST(NULL AS VARCHAR) AS"
        " candidate_id, CAST(NULL AS VARCHAR) AS payee_state, false AS is_in_kind, true AS counted"
        f" FROM (VALUES {payments}) AS t(jurisdiction, cycle, committee_id, payee_key, payee_name,"
        " payee_city, payee_is_person, amount)"
    )
    con.execute("CREATE TABLE payee_no_page (payee_key VARCHAR PRIMARY KEY)")
    for model in PAYEE_MODELS:
        run_model(con, model)


def payee_page(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def test_a_payee_paid_in_two_jurisdictions_is_one_with_its_money_split() -> None:
    with duckdb.connect() as con:
        payee_models(con, f"{FEDERAL_PAYMENTS}, {STATE_PAYMENTS}")
        acme = f"payee_id = '{payee_page('ACME')}'"

        assert con.execute(f"SELECT total_all_cycles FROM payee WHERE {acme}").fetchall() == [
            (Decimal("9770.00"),)
        ]
        assert con.execute(
            "SELECT jurisdiction, cycle, total, committee_count FROM payee_cycle"
            f" WHERE {acme} ORDER BY cycle, jurisdiction"
        ).fetchall() == [
            ("US", 2022, Decimal("200.00"), 1),
            ("MA", 2024, Decimal("9030.00"), 2),
            ("US", 2024, Decimal("540.00"), 2),
        ]
        # Each jurisdiction's payers are a list of their own.
        assert con.execute(
            "SELECT jurisdiction, rank, committee_id, amount FROM payee_top_payer"
            f" WHERE {acme} AND cycle = 2024 ORDER BY jurisdiction, rank"
        ).fetchall() == [
            ("MA", 1, "MA-1", Decimal("9000.00")),
            ("MA", 2, "MA-2", Decimal("30.00")),
            ("US", 1, "C1", Decimal("500.00")),
            ("US", 2, "C2", Decimal("40.00")),
        ]
        for check in ("gold_payee_page", "gold_payee_top_payer_amount", "gold_payee_lookup_key"):
            assert not con.execute(render(SQL / "checks" / f"{check}.sql", {})).fetchall(), check


def test_a_states_payments_decide_no_federal_payees_page_or_name() -> None:
    """A key with federal rows has a page, or none, by those alone, and the name they give it; the
    state fills in the city no federal row reports. A key only the state has goes by its rows."""
    with duckdb.connect() as con:
        payee_models(con, f"{FEDERAL_PAYMENTS}, {STATE_PAYMENTS}")

        assert con.execute(
            "SELECT payee_key, display_name, city FROM payee ORDER BY payee_key"
        ).fetchall() == [("ACME", "ACME INC", "Boston"), ("PRINTER", "Printer LLC", "Lynn")]
        assert con.execute(
            "SELECT payee_key, committee_id, name FROM payee_lookup"
            " ORDER BY payee_key, committee_id"
        ).fetchall() == [
            ("DOE JANE", "C1", "DOE, JANE"),
            ("DOE JANE", "MA-1", "Jane Doe"),
            ("SAM SAMPLE", "MA-1", "Sam Sample"),
        ]


def test_a_states_payments_move_no_federal_row_of_a_payee_table() -> None:
    def federal(payments: str) -> dict[str, list[tuple[Any, ...]]]:
        with duckdb.connect() as con:
            payee_models(con, payments)
            return {
                table: con.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY ALL").fetchall()
                for table, where in (
                    ("committee_top_payee", "committee_id NOT LIKE 'MA-%'"),
                    ("payee_cycle", "jurisdiction = 'US'"),
                    ("payee_top_payer", "jurisdiction = 'US'"),
                    ("payee_lookup", "committee_id NOT LIKE 'MA-%'"),
                )
            }

    alone = federal(FEDERAL_PAYMENTS)

    assert all(alone.values())
    assert federal(f"{FEDERAL_PAYMENTS}, {STATE_PAYMENTS}") == alone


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
