"""Gold's ballot measure tables (state foundation spec §7, NEU-3140) on hand-made silver rows: each
side's money, its committees and who gave most to them; and their checks failing on rows the models
never write. The fixture cycle's own measures are in `test_state_gold.py`."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest

from fundlens.transform.runner import render
from fundlens.transform.state import canonical_columns

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ROOT / "sql" / "checks"
MODELS = (
    "31_ballot_measure_committee.sql",
    "32_ballot_measure.sql",
    "33_ballot_measure_top_donor.sql",
)
Q1, Q2, Q3 = (f"XX-2024-question-{number}" for number in (1, 2, 3))
COMMON = {"cycle": 2024, "source": "ocpf", "jurisdiction": "XX"}
TABLES = (
    "ballot_measure",
    "ballot_measure_committee",
    "ballot_measure_spending",
    "committee",
    "committee_transfer",
    "contribution",
    "organization_receipt",
    "reported_total",
)
CHECKED = (
    "gold_ballot_measure_committee.sql",
    "gold_ballot_measure_top_donor_amount.sql",
    "gold_ballot_measure_total.sql",
)


@pytest.fixture(scope="module")
def silver_ddl() -> str:
    """The silver tables the models read, empty, in their published columns."""
    statements = ["CREATE SCHEMA silver"]
    for table in TABLES:
        columns = canonical_columns(ROOT / "docs" / "dataset", table)
        listed = ", ".join(f'"{name}" {kind}' for name, kind in columns)
        statements.append(f"CREATE TABLE silver.{table} ({listed})")
    return "; ".join(statements)


def insert(con: duckdb.DuckDBPyConnection, table: str, *rows: dict[str, Any]) -> None:
    for row in rows:
        values = COMMON | row
        con.execute(
            f"INSERT INTO silver.{table} ({', '.join(values)})"
            f" VALUES ({', '.join('?' for _ in values)})",
            list(values.values()),
        )


def gift(committee: str, donor: int | None, amount: int, **more: Any) -> dict[str, Any]:
    return {
        "recipient_committee_id": committee,
        "donor_id": donor,
        "amount": amount,
        "is_self_funding": False,
        "transaction_type": "201",
    } | more


def keyed(committee: str, key: str, name: str, amount: int) -> dict[str, Any]:
    """A gift with no donor: its contributor key, and the name it was reported under."""
    return gift(committee, None, amount, contributor_key=key, contributor_name=name)


def receipt(committee: str, name: str, amount: int, **more: Any) -> dict[str, Any]:
    return {
        "recipient_committee_id": committee,
        "organization_key": name.upper(),
        "organization_name": name,
        "amount": amount,
        "is_returned_cost": False,
        "transaction_type": "211",
    } | more


def transfer(giver: str, committee: str, amount: int) -> dict[str, Any]:
    return {
        "from_committee_id": giver,
        "to_committee_id": committee,
        "amount": amount,
        "side": "receipt",
        "transaction_type": "202",
    }


@pytest.fixture
def con(silver_ddl: str) -> Iterator[duckdb.DuckDBPyConnection]:
    """Two committees for question 1, one of them for question 2 too, and one against question 1;
    question 2's opponent has filed nothing, and question 3 has no committee."""
    with duckdb.connect() as con:
        con.execute(silver_ddl)
        con.execute(
            "CREATE TABLE donor AS SELECT * FROM (VALUES (1, 'ROE, JANE'), (2, 'DOE, JOHN'))"
            " AS t(donor_id, display_name)"
        )
        con.execute(
            "CREATE TABLE silver_held AS SELECT 'ballot_measure_spending' AS silver_table,"
            " 'XX' AS jurisdiction, 2024 AS cycle"
        )
        insert(
            con,
            "ballot_measure",
            *({"measure_id": q, "number": n, "title": q} for n, q in enumerate((Q1, Q2, Q3), 1)),
        )
        insert(
            con,
            "ballot_measure_committee",
            {"measure_id": Q1, "committee_id": "XX-YES", "side": "support"},
            {"measure_id": Q1, "committee_id": "XX-BOTH", "side": "support"},
            {"measure_id": Q1, "committee_id": "XX-NO", "side": "oppose"},
            {"measure_id": Q2, "committee_id": "XX-BOTH", "side": "support"},
            {"measure_id": Q2, "committee_id": "XX-LATE", "side": "oppose"},
        )
        insert(
            con,
            "committee",
            *(
                {"committee_id": f"XX-{name}", "name": f"{name} COMMITTEE"}
                for name in ("YES", "BOTH", "NO", "PAC")
            ),
        )
        insert(
            con,
            "reported_total",
            {"committee_id": "XX-YES", "receipts": 1000},
            {"committee_id": "XX-BOTH", "receipts": 200},
            {"committee_id": "XX-NO", "receipts": 50},
        )
        yield con


def build(con: duckdb.DuckDBPyConnection) -> None:
    for model in MODELS:
        con.execute(render(ROOT / "sql" / "gold" / model, {}))


def failing(con: duckdb.DuckDBPyConnection, check: str) -> list[tuple[Any, ...]]:
    return con.execute(render(CHECKS / check, {})).fetchall()


def top(con: duckdb.DuckDBPyConnection, measure: str, side: str) -> list[tuple[Any, ...]]:
    return con.execute(
        "SELECT kind, coalesce(CAST(donor_id AS VARCHAR), organization_key, committee_id,"
        " contributor_key), name, amount"
        " FROM ballot_measure_top_donor WHERE measure_id = ? AND side = ? ORDER BY rank",
        [measure, side],
    ).fetchall()


def test_a_sides_total_is_its_committees_receipts_a_shared_one_whole_in_each(
    con: duckdb.DuckDBPyConnection,
) -> None:
    build(con)

    assert con.execute(
        "SELECT measure_id, raised_support, raised_oppose, committee_count_support,"
        " committee_count_oppose FROM ballot_measure ORDER BY number"
    ).fetchall() == [
        (Q1, 1200, 50, 2, 1),
        # Its opponent has filed nothing: not known, which is no $0
        (Q2, 200, None, 1, 1),
        (Q3, 0, 0, 0, 0),
    ]
    assert con.execute(
        "SELECT measure_id, committee_id, name, raised, is_shared FROM ballot_measure_committee"
        " ORDER BY measure_id, committee_id"
    ).fetchall() == [
        (Q1, "XX-BOTH", "BOTH COMMITTEE", 200, True),
        (Q1, "XX-NO", "NO COMMITTEE", 50, False),
        (Q1, "XX-YES", "YES COMMITTEE", 1000, False),
        (Q2, "XX-BOTH", "BOTH COMMITTEE", 200, True),
        (Q2, "XX-LATE", None, None, False),
    ]
    assert failing(con, "gold_ballot_measure_total.sql") == []


def test_gifts_in_kind_are_beside_the_money_raised_and_never_in_it(
    con: duckdb.DuckDBPyConnection,
) -> None:
    insert(con, "contribution", gift("XX-YES", 1, 5, transaction_type="401"), gift("XX-YES", 1, 9))
    insert(con, "organization_receipt", receipt("XX-BOTH", "Acme", 70, transaction_type="405"))
    insert(con, "committee_transfer", transfer("XX-PAC", "XX-NO", 30) | {"transaction_type": "402"})

    build(con)

    assert con.execute(
        "SELECT raised_support, in_kind_support, raised_oppose, in_kind_oppose"
        " FROM ballot_measure ORDER BY number"
    ).fetchall() == [(1200, 75, 50, 30), (200, 70, None, None), (0, 0, 0, 0)]


def test_a_source_whose_in_kind_codes_are_not_known_has_none_given(
    con: duckdb.DuckDBPyConnection,
) -> None:
    con.execute("UPDATE silver.ballot_measure_committee SET source = 'another'")

    build(con)

    assert con.execute("SELECT DISTINCT in_kind FROM ballot_measure_committee").fetchall() == [
        (None,)
    ]


def test_others_spending_is_its_own_figure_and_null_where_the_build_lacks_it(
    con: duckdb.DuckDBPyConnection,
) -> None:
    spent = {"measure_id": Q1, "side": "oppose", "spender_id": "XX-9"}
    insert(con, "ballot_measure_spending", spent | {"amount": 10}, spent | {"amount": 15})
    figures = "SELECT spending_support, spending_oppose FROM ballot_measure ORDER BY number"

    build(con)
    assert con.execute(figures).fetchall() == [(0, 25), (0, 0), (0, 0)]
    assert failing(con, "gold_ballot_measure_total.sql") == []

    con.execute("DELETE FROM silver_held")
    con.execute("DROP TABLE ballot_measure")
    con.execute(render(ROOT / "sql" / "gold" / "32_ballot_measure.sql", {}))
    assert con.execute(figures).fetchall() == [(None, None)] * 3


def test_a_sides_top_donors_are_people_organizations_and_committees_ranked_together(
    con: duckdb.DuckDBPyConnection,
) -> None:
    insert(
        con,
        "contribution",
        # Given to both of the side's committees, less a refund
        gift("XX-YES", 1, 300),
        gift("XX-BOTH", 1, 100),
        gift("XX-YES", 1, -50),
        # Nets to nothing, or is a candidate's own
        gift("XX-YES", 2, 40),
        gift("XX-YES", 2, -40),
        gift("XX-YES", 2, 9000, is_self_funding=True),
    )
    insert(
        con,
        "organization_receipt",
        receipt("XX-YES", "Acme", 100),
        receipt("XX-BOTH", "ACME", 400),
        receipt("XX-YES", "Tax Refund", 9000, is_returned_cost=True),
    )
    insert(
        con,
        "committee_transfer",
        transfer("XX-PAC", "XX-YES", 350),
        # Filed no report in the cycle, so has no page
        transfer("XX-GONE", "XX-YES", 9000),
    )

    build(con)

    assert top(con, Q1, "support") == [
        ("organization", "ACME", "ACME", 500),
        ("committee", "XX-PAC", "PAC COMMITTEE", 350),
        ("donor", "1", "ROE, JANE", 350),
    ]
    # The shared committee's donors are on its other measure too, with what they gave it.
    assert top(con, Q2, "support") == [
        ("organization", "ACME", "ACME", 400),
        ("donor", "1", "ROE, JANE", 100),
    ]
    assert top(con, Q1, "oppose") == []
    for check in CHECKED:
        assert failing(con, check) == [], check


def test_a_gift_with_no_donor_is_listed_under_its_contributor_key_among_the_other_kinds(
    con: duckdb.DuckDBPyConnection,
) -> None:
    poe, poe_moved = "POE, ANN|02139||", "POE, ANN|02140||"
    insert(
        con,
        "contribution",
        gift("XX-YES", 1, 300),
        # One key to both of the side's committees, under the spelling of its largest gift
        keyed("XX-YES", poe, "Poe, Ann", 150),
        keyed("XX-BOTH", poe, "POE, ANN", 250),
        # The same name at another ZIP code is a row of its own
        keyed("XX-YES", poe_moved, "Poe, Ann", 200),
        # Nets to nothing, or is a candidate's own
        keyed("XX-YES", "NIL, BOB|02139||", "Nil, Bob", 60),
        keyed("XX-YES", "NIL, BOB|02139||", "Nil, Bob", -60),
        keyed("XX-YES", "OWN, SUE|02139||", "Own, Sue", 9000) | {"is_self_funding": True},
    )
    insert(con, "organization_receipt", receipt("XX-YES", "Acme", 500))
    insert(con, "committee_transfer", transfer("XX-PAC", "XX-YES", 250))

    build(con)

    assert top(con, Q1, "support") == [
        ("organization", "ACME", "Acme", 500),
        ("contributor", poe, "POE, ANN", 400),
        ("donor", "1", "ROE, JANE", 300),
        ("committee", "XX-PAC", "PAC COMMITTEE", 250),
        ("contributor", poe_moved, "Poe, Ann", 200),
    ]
    assert top(con, Q2, "support") == [("contributor", poe, "POE, ANN", 250)]
    for check in CHECKED:
        assert failing(con, check) == [], check


def test_a_cycle_with_no_donors_yet_lists_no_person(con: duckdb.DuckDBPyConnection) -> None:
    """A state's pages name nobody until its joins have passed their check (ADR-0017)."""
    insert(con, "contribution", keyed("XX-YES", "POE, ANN|02139||", "Poe, Ann", 150))
    insert(con, "organization_receipt", receipt("XX-YES", "Acme", 100))

    build(con)

    assert top(con, Q1, "support") == [("organization", "ACME", "Acme", 100)]
    assert failing(con, "gold_ballot_measure_top_donor_amount.sql") == []


def test_the_check_fails_when_a_giver_who_belongs_in_a_full_list_is_missing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    """102 people gave $1 to $102: the least two are rightly in no row. The other side's donor is
    what makes the cycle a resolved one."""
    check = "gold_ballot_measure_top_donor_amount.sql"
    insert(
        con,
        "contribution",
        gift("XX-NO", 1, 5),
        *(keyed("XX-YES", f"P{n}|||", f"Person {n}", n) for n in range(1, 103)),
    )
    build(con)
    assert len(top(con, Q1, "support")) == 100
    assert failing(con, check) == []

    # As a model that never saw the largest giver would have it: 100 rows, each of them right.
    con.execute("DELETE FROM ballot_measure_top_donor WHERE name = 'Person 102'")
    con.execute("UPDATE ballot_measure_top_donor SET rank = rank - 1")
    con.execute(
        f"INSERT INTO ballot_measure_top_donor BY NAME SELECT '{Q1}' AS measure_id,"
        " 'support' AS side, 100 AS rank, 'contributor' AS kind, 'P2|||' AS contributor_key,"
        " 'Person 2' AS name, 2 AS amount"
    )

    assert [(row[3], row[4], row[6], row[7]) for row in failing(con, check)] == [
        ("contributor", "P102|||", None, 102)
    ]


@pytest.mark.parametrize("kind", ["donor", "organization", "committee", "contributor"])
def test_the_check_fails_when_a_giver_is_missing_from_a_short_list(
    con: duckdb.DuckDBPyConnection, kind: str
) -> None:
    insert(con, "contribution", gift("XX-YES", 1, 9), keyed("XX-YES", "POE, ANN|||", "Poe", 8))
    insert(con, "organization_receipt", receipt("XX-YES", "Acme", 7))
    insert(con, "committee_transfer", transfer("XX-PAC", "XX-YES", 6))
    build(con)
    con.execute("DELETE FROM ballot_measure_top_donor WHERE kind = ?", [kind])

    [missing] = failing(con, "gold_ballot_measure_top_donor_amount.sql")
    assert (missing[0], missing[1], missing[2], missing[3]) == (Q1, "support", None, kind)


def test_federal_money_is_in_no_measure(con: duckdb.DuckDBPyConnection) -> None:
    insert(con, "contribution", gift("XX-YES", 1, 300) | {"jurisdiction": "US"})

    build(con)

    assert top(con, Q1, "support") == []


def test_the_checks_fail_on_totals_and_donors_silver_does_not_hold(
    con: duckdb.DuckDBPyConnection,
) -> None:
    insert(con, "contribution", gift("XX-YES", 1, 300), gift("XX-NO", 2, 20))
    build(con)
    con.execute(f"UPDATE ballot_measure SET raised_support = 1 WHERE measure_id = '{Q1}'")
    con.execute(f"UPDATE ballot_measure SET raised_oppose = 0 WHERE measure_id = '{Q2}'")
    con.execute(f"UPDATE ballot_measure SET spending_oppose = 5 WHERE measure_id = '{Q3}'")
    con.execute("UPDATE ballot_measure_top_donor SET amount = 301 WHERE donor_id = 1")
    con.execute("UPDATE ballot_measure_top_donor SET committee_id = 'XX-NO' WHERE donor_id = 2")

    wrong = failing(con, "gold_ballot_measure_total.sql")
    assert sorted((row[0], row[1]) for row in wrong) == [
        (Q1, "support"),
        (Q2, "oppose"),
        (Q3, "oppose"),
    ]
    listed = failing(con, "gold_ballot_measure_top_donor_amount.sql")
    assert sorted((row[1], row[6], row[7]) for row in listed) == [
        ("oppose", Decimal(20), Decimal(20)),
        ("support", Decimal(301), Decimal(300)),
    ]


def test_the_committee_check_fails_on_a_wrong_mark_or_figure(
    con: duckdb.DuckDBPyConnection,
) -> None:
    build(con)
    con.execute("UPDATE ballot_measure_committee SET is_shared = true WHERE side = 'oppose'")
    con.execute("DELETE FROM ballot_measure_committee WHERE committee_id = 'XX-YES'")
    con.execute(f"UPDATE ballot_measure SET in_kind_oppose = 9 WHERE measure_id = '{Q3}'")

    assert sorted(failing(con, "gold_ballot_measure_committee.sql")) == [
        ("committee", Q1, "XX-NO"),
        ("committee", Q1, "XX-YES"),
        ("committee", Q2, "XX-LATE"),
        ("in kind", Q3, "oppose"),
    ]
