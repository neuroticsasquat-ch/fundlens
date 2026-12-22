"""`sql/raw_receipt.sql` (every-FEC-dollar spec §9, ADR-0018, NEU-2206) on hand-made filings and
bulk rows: the cents and signs a counted raw filing corrects in `indiv` and `oth`, the itemized
rows and whole reports the bulk files lack that it adds to `indiv`, and the rows it leaves alone."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.fec.files import CATALOGUE
from fundlens.fec.raw_filings import FILING_COLUMNS, SCHEDULE_A_COLUMNS
from fundlens.transform.runner import render

SQL = Path(__file__).resolve().parents[2] / "sql"
RAW_FILING = SQL / "silver" / "00_raw_filing.sql"
RAW_RECEIPT = SQL / "raw_receipt.sql"
CMTE, OTHER, CONDUIT = "C00100001", "C00100002", "C00401224"
DAY = "20240715"
# FEC's own SUB_IDs are 19 digits starting 4; the ones the model makes start here.
MADE = 9_000_000_000_000_000_000


@pytest.fixture
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        columns = ", ".join(f"{name} {kind}" for name, kind in FILING_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_filing ({columns})")
        columns = ", ".join(f"{name} {kind}" for name, kind in SCHEDULE_A_COLUMNS.items())
        connection.execute(f"CREATE TABLE electronic_schedule_a ({columns})")
        connection.execute("CREATE TABLE conduit (committee_id VARCHAR)")
        connection.execute("INSERT INTO conduit VALUES (?)", [CONDUIT])
        for name in ("indiv", "oth"):
            bulk = ", ".join(
                f'"{column}" {kind}' for column, kind in CATALOGUE[name].columns.items()
            )
            connection.execute(f"CREATE TABLE {name}_rows ({bulk})")
            connection.execute(f"CREATE VIEW {name} AS SELECT * FROM {name}_rows")
        yield connection


def filed(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    *,
    committee: str = CMTE,
    form: str = "F3XN",
    end: date = date(2024, 6, 30),
    amends: int | None = None,
    day: str = DAY,
) -> None:
    """A raw filing (`electronic_filing`), a Form 3X report ending `end`, first read on `day`."""
    con.execute(
        "INSERT INTO electronic_filing VALUES (?, strptime(left(?, 8), '%Y%m%d')::DATE, ?, '8.4',"
        " NULL, ?, ?, ?, 'Q2', NULL, ?, ?)",
        [day, day, filing, amends, form, committee, end, date(2024, 7, 15)],
    )


def receipt(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    tran_id: str,
    amount: str,
    *,
    line: str = "SA11AI",
    entity: str = "IND",
    memo_code: str | None = None,
    day: str = DAY,
    name: str = "DONOR, PAT",
    back_ref: str | None = None,
) -> None:
    """A raw Schedule A row (`electronic_schedule_a`) of the day's Parquet."""
    con.execute(
        "INSERT INTO electronic_schedule_a (day, filing, line, tran_id, back_ref, entity, name,"
        " city, state, zip, date, amount, amount_raw, employer, occupation, donor_committee_id,"
        " memo_code, memo_text) VALUES (?, ?, ?, ?, ?, ?, ?, 'TOWSON', 'MD', '21204', '20240512',"
        " ?, ?, 'ACME', 'CLERK', '', ?, 'A MEMO')",
        [day, filing, line, tran_id, back_ref, entity, name, Decimal(amount), amount, memo_code],
    )


def bulk(
    con: duckdb.DuckDBPyConnection,
    filing: int,
    tran_id: str,
    amount: str,
    sub_id: int,
    *,
    file: str = "indiv",
    committee: str = CMTE,
    type: str = "15",
    dated: str = "05122024",
) -> None:
    """A bulk row (`indiv`, or `oth`), its amount in whole dollars."""
    con.execute(
        f"INSERT INTO {file}_rows (CMTE_ID, TRANSACTION_TP, ENTITY_TP, NAME, TRANSACTION_DT,"
        " TRANSACTION_AMT, TRAN_ID, FILE_NUM, SUB_ID)"
        " VALUES (?, ?, 'IND', 'DONOR, PAT', ?, ?, ?, ?, ?)",
        [committee, type, dated, Decimal(amount), tran_id, filing, sub_id],
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    """The cycle's `raw_filing`, then the receipts model."""
    con.execute(render(RAW_FILING, {"cycle": 2024}))
    con.execute(render(RAW_RECEIPT, {"cycle": 2024}))


def recovered(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str, Decimal]]:
    """The rows `indiv` holds that the raw filings gave it: file number, TRAN_ID, amount."""
    return [
        (int(filing), tran_id, amount)
        for filing, tran_id, amount in con.execute(
            "SELECT FILE_NUM, TRAN_ID, TRANSACTION_AMT FROM indiv WHERE from_raw_filing"
            " ORDER BY FILE_NUM, TRAN_ID"
        ).fetchall()
    ]


def test_a_row_the_bulk_files_lack_is_added_to_indiv_as_a_type_15_with_its_filed_cents(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    receipt(con, 100, "SA11AI.1", "250.25", name="MISSING, MARY")

    build(con)

    row = con.execute(
        "SELECT CMTE_ID, AMNDT_IND, RPT_TP, TRANSACTION_TP, ENTITY_TP, NAME, CITY, STATE,"
        " ZIP_CODE, EMPLOYER, OCCUPATION, TRANSACTION_DT, TRANSACTION_AMT, TRAN_ID, FILE_NUM,"
        " MEMO_CD, MEMO_TEXT, from_raw_filing FROM indiv"
    ).fetchall()
    assert row == [
        (
            CMTE,
            "N",
            "Q2",
            "15",
            "IND",
            "MISSING, MARY",
            "TOWSON",
            "MD",
            "21204",
            "ACME",
            "CLERK",
            "05122024",
            Decimal("250.25"),
            "SA11AI.1",
            100,
            None,
            "A MEMO",
            True,
        )
    ]


def test_the_id_made_for_a_recovered_row_is_above_fecs_and_depends_on_its_filing_and_tran_id_alone(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # The same on every build, so a row keeps its id from one transform to the next.
    filed(con, 100)
    receipt(con, 100, "SA11AI.1", "10.00")
    receipt(con, 100, "SA11AI.2", "10.00")

    build(con)

    ids = {
        tran_id: sub_id
        for tran_id, sub_id in con.execute("SELECT TRAN_ID, SUB_ID FROM indiv").fetchall()
    }
    assert len(set(ids.values())) == 2
    assert all(MADE <= sub_id < 2**63 for sub_id in ids.values())
    # An MD5 of '100|SA11AI.1', not DuckDB's `hash`, which no release promises to keep.
    assert ids["SA11AI.1"] == 9_000_000_000_000_000_000 + 32_822_984_303_949_651


def test_a_whole_report_the_bulk_files_lack_is_recovered_beside_one_they_hold(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # 100's rows are in bulk but one; 101 has none at all (the DSCC's June 2024 monthly).
    filed(con, 100)
    filed(con, 101, end=date(2024, 3, 31))
    bulk(con, 100, "SA11AI.1", "40", 4_000_000_000_000_000_001)
    receipt(con, 100, "SA11AI.1", "40.00")
    receipt(con, 100, "SA11AI.2", "7.50")
    receipt(con, 101, "SA11AI.1", "1000.10")
    receipt(con, 101, "SA11AI.2", "2000.20")

    build(con)

    assert recovered(con) == [
        (100, "SA11AI.2", Decimal("7.50")),
        (101, "SA11AI.1", Decimal("1000.10")),
        (101, "SA11AI.2", Decimal("2000.20")),
    ]


def test_the_filed_amount_replaces_a_bulk_amount_rounded_to_whole_dollars(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    bulk(con, 100, "SA11AI.1", "10", 4_000_000_000_000_000_001)
    receipt(con, 100, "SA11AI.1", "10.40")
    # An `oth` row too.
    bulk(con, 100, "SA11C.1", "6", 4_000_000_000_000_000_002, file="oth", type="18U")
    receipt(con, 100, "SA11C.1", "5.75", line="SA11C", entity="PAC")

    build(con)

    assert con.execute("SELECT TRANSACTION_AMT FROM indiv").fetchall() == [(Decimal("10.40"),)]
    assert con.execute("SELECT TRANSACTION_AMT, from_raw_filing FROM oth").fetchall() == [
        (Decimal("5.75"), False)
    ]
    # No row was added by either.
    assert recovered(con) == []


def test_a_filed_sign_replaces_the_bulk_one_on_an_itemized_line_and_never_on_another(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # Q9k: one DCCC 15 filed at $50,000 is written -$50,000 in `indiv`. Q4e: 415,742 matchs have
    # the opposite sign, and the bulk files file offsets and refunds the other way round on other
    # lines on purpose.
    filed(con, 100)
    bulk(con, 100, "SA11AI.1", "-50000", 4_000_000_000_000_000_001)
    receipt(con, 100, "SA11AI.1", "50000.00")
    bulk(con, 100, "SA15.1", "-25", 4_000_000_000_000_000_002)
    receipt(con, 100, "SA15.1", "25.00", line="SA15")
    # A line other than an itemized one still takes cents: under a dollar of difference.
    bulk(con, 100, "SA15.2", "26", 4_000_000_000_000_000_003)
    receipt(con, 100, "SA15.2", "25.60", line="SA15")

    build(con)

    assert dict(con.execute("SELECT TRAN_ID, TRANSACTION_AMT FROM indiv").fetchall()) == {
        "SA11AI.1": Decimal("50000.00"),
        "SA15.1": Decimal("-25.00"),
        "SA15.2": Decimal("25.60"),
    }


def test_of_a_key_twice_in_bulk_only_the_first_row_by_sub_id_is_corrected(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    bulk(con, 100, "SA11AI.1", "10", 4_000_000_000_000_000_002)
    bulk(con, 100, "SA11AI.1", "11", 4_000_000_000_000_000_001)
    receipt(con, 100, "SA11AI.1", "10.60")

    build(con)

    assert dict(con.execute("SELECT SUB_ID, TRANSACTION_AMT FROM indiv").fetchall()) == {
        4_000_000_000_000_000_001: Decimal("10.60"),
        4_000_000_000_000_000_002: Decimal("10.00"),
    }


@pytest.mark.parametrize(
    ("line", "entity", "memo_code"),
    [
        # A memo line is no gift of its own (ADR-0004; the orphaned-attribution rule is bulk's).
        ("SA11AI", "IND", "X"),
        # A line FEC's itemized figure leaves out.
        ("SA11C", "IND", None),
        ("SA17", "IND", None),
        ("SA15", "IND", None),
        # Form 3L's bundled line (NEU-3156): the gifts it sums are the individuals' already, and
        # the line names the lobbyist who bundled them, who is silver `bundler`'s.
        ("SA3L", "IND", None),
        ("SA3L", "ORG", None),
        # A committee's gift is committee_transfer's, which the bulk files' `oth` holds.
        ("SA11AI", "PAC", None),
        ("SA11AI", "", None),
    ],
)
def test_a_row_that_is_a_memo_line_or_on_another_line_or_not_from_a_person_is_not_recovered(
    con: duckdb.DuckDBPyConnection, line: str, entity: str, memo_code: str | None
) -> None:
    filed(con, 100)
    receipt(con, 100, "T.1", "99.99", line=line, entity=entity, memo_code=memo_code)

    build(con)

    assert recovered(con) == []


def test_an_individuals_line_on_form_3p_and_an_organization_are_recovered(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100, form="F3PN")
    receipt(con, 100, "SA17A.1", "300.30", line="SA17A")
    receipt(con, 100, "SA11A1.2", "2.02", line="SA11A1", entity="ORG", name="ACME WIDGETS INC")

    build(con)

    assert recovered(con) == [
        (100, "SA11A1.2", Decimal("2.02")),
        (100, "SA17A.1", Decimal("300.30")),
    ]


def test_only_the_filing_that_counts_is_read_and_a_conduits_filings_are_left_alone(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # An original and its amendment: R1 counts the amendment. A conduit's own filing is no one's.
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    filed(con, 200, committee=CONDUIT)
    for filing in (100, 101, 200):
        receipt(con, filing, "SA11AI.1", "5.00")
    # An amendment of a report that is not the committee's latest of its coverage end is not counted
    # either: a later new filing of the same report replaces it (Q6h).
    filed(con, 300, committee=OTHER)
    filed(con, 305, committee=OTHER, form="F3XT")
    for filing in (300, 305):
        receipt(con, filing, "SA11AI.9", "6.00")

    build(con)

    assert recovered(con) == [
        (101, "SA11AI.1", Decimal("5.00")),
        (305, "SA11AI.9", Decimal("6.00")),
    ]


def test_a_filing_in_two_days_files_is_read_once_from_the_day_that_names_it(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # FEC adds filings to past days: 100 is in both days' Parquet, `electronic_filing` names the
    # first, so the second's copy of each row (maybe one more) is not read.
    filed(con, 100, day="20240715")
    receipt(con, 100, "SA11AI.1", "5.00", day="20240715")
    receipt(con, 100, "SA11AI.1", "5.00", day="20240716")
    receipt(con, 100, "SA11AI.2", "5.00", day="20240716")

    build(con)

    assert recovered(con) == [(100, "SA11AI.1", Decimal("5.00"))]


def test_an_amendment_the_bulk_files_lack_is_left_to_the_earlier_filing_they_hold(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # FEC kept the original's rows for the report and none of the amendment's: adding the
    # amendment's would count the report twice.
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    bulk(con, 100, "SA11AI.1", "5", 4_000_000_000_000_000_001)
    receipt(con, 101, "SA11AI.1", "5.00")
    receipt(con, 101, "SA11AI.2", "9.00")

    build(con)

    assert recovered(con) == []
    assert con.execute("SELECT filing FROM raw_receipt_skipped").fetchall() == [(101,)]


def test_an_amendment_the_bulk_files_hold_some_of_is_completed_from_the_raw_filing(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NRCC's 1818288 lacked 26,698 of its 38,729 rows (Q9f): the rows it has are its own.
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    bulk(con, 101, "SA11AI.1", "5", 4_000_000_000_000_000_001)
    receipt(con, 101, "SA11AI.1", "5.00")
    receipt(con, 101, "SA11AI.2", "9.00")

    build(con)

    assert recovered(con) == [(101, "SA11AI.2", Decimal("9.00"))]
    assert con.execute("SELECT count(*) FROM raw_receipt_skipped").fetchall() == [(0,)]


def test_a_cycle_with_no_raw_filings_leaves_the_bulk_rows_as_they_are(
    con: duckdb.DuckDBPyConnection,
) -> None:
    bulk(con, 100, "SA11AI.1", "5", 4_000_000_000_000_000_001)

    build(con)

    assert con.execute("SELECT TRANSACTION_AMT, from_raw_filing FROM indiv").fetchall() == [
        (Decimal("5.00"), False)
    ]
    assert con.execute("SELECT count(*) FROM oth").fetchall() == [(0,)]
    # `indiv` and `oth` end in the same column, so a model's `SELECT *` of both lines up.
    indiv, oth = (
        [name for name, *_ in con.execute(f"DESCRIBE {view}").fetchall()]
        for view in ("indiv", "oth")
    )
    assert indiv == oth
    assert indiv[-2:] == ["filed_code", "from_raw_filing"]


def test_a_bulk_row_carries_the_line_its_raw_record_is_filed_on_and_a_row_with_none_carries_null(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-2404: DemocracyFirst PAC's two type-10 rows are on SA17 in the raw filing, and nothing
    # in the bulk row says so.
    filed(con, 100)
    filed(con, 101, end=date(2024, 3, 31), committee=OTHER)
    bulk(con, 100, "10284089", "50000", 4_000_000_000_000_000_001, type="10")
    receipt(con, 100, "10284089", "50000.00", line="SA17", entity="ORG")
    bulk(con, 100, "SA11AI.2", "40", 4_000_000_000_000_000_002)
    receipt(con, 100, "SA11AI.2", "40.00")
    # An `oth` row, and an `indiv` row of a filing the raw filings do not hold.
    bulk(con, 100, "SA11C.1", "6", 4_000_000_000_000_000_003, file="oth", type="18U")
    receipt(con, 100, "SA11C.1", "6.00", line="SA11C", entity="PAC")
    bulk(con, 999, "X.1", "5", 4_000_000_000_000_000_004)
    # A raw row on an itemized line that no bulk row has, recovered, carries its own.
    receipt(con, 100, "SA11AI.3", "7.50")

    build(con)

    assert con.execute("SELECT TRAN_ID, filed_code FROM indiv ORDER BY TRAN_ID").fetchall() == [
        ("10284089", "SA17"),
        ("SA11AI.2", "SA11AI"),
        ("SA11AI.3", "SA11AI"),
        ("X.1", None),
    ]
    assert con.execute("SELECT filed_code FROM oth").fetchall() == [("SA11C",)]


def test_a_filing_that_does_not_count_gives_its_bulk_rows_no_filed_code(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # 100 is amended by 101, so only 101 counts (R1); its rows' lines are 101's, not 100's.
    filed(con, 100)
    filed(con, 101, amends=100, form="F3XA")
    bulk(con, 100, "A.1", "5", 4_000_000_000_000_000_001)
    receipt(con, 100, "A.1", "5.00", line="SA17")

    build(con)

    assert con.execute("SELECT filed_code FROM indiv").fetchall() == [(None,)]


def memo_parents(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str, bool]]:
    """What the raw filings say of each memo line's parent: filing, TRAN_ID, whether the line is a
    gift of its own (`raw_memo_parent`)."""
    return [
        (int(filing), tran_id, is_gift)
        for filing, tran_id, is_gift in con.execute(
            "SELECT filing, tran_id, is_gift FROM raw_memo_parent ORDER BY filing, tran_id"
        ).fetchall()
    ]


def test_a_memo_line_is_a_gift_of_its_own_only_when_its_parent_is_no_memo_line_and_not_in_bulk(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-2275. P1 is a non-memo row the bulk files omit, P2 a memo line they omit (the Republican
    # Leadership Fund's, Q8f), P3 a non-memo row they hold (Q8e's 40 double-counted lines).
    filed(con, 100)
    receipt(con, 100, "P1", "10000", line="SA11C")
    receipt(con, 100, "P2", "10000", memo_code="X")
    receipt(con, 100, "P3", "10000")
    bulk(con, 100, "P3", "10000", 4_000_000_000_000_000_001)
    for number in (1, 2, 3):
        receipt(con, 100, f"M{number}", "500", memo_code="X", back_ref=f"P{number}")

    build(con)

    assert memo_parents(con) == [(100, "M1", True), (100, "M2", False), (100, "M3", False)]


def test_a_parent_held_by_oth_and_not_indiv_is_in_bulk_too(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    receipt(con, 100, "P1", "10000", entity="ORG")
    bulk(con, 100, "P1", "10000", 4_000_000_000_000_000_001, file="oth")
    receipt(con, 100, "M1", "500", memo_code="X", back_ref="P1")

    build(con)

    assert memo_parents(con) == [(100, "M1", False)]


def test_a_memo_line_is_no_gift_of_its_own_when_its_parent_is_a_row_the_raw_filing_gives_indiv(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-3285. Fairshake's filing 1752853: a $14,000,000 gift from an organization the bulk files
    # omit, two $7,000,000 memo lines naming it. The recovery adds the parent as a row, so the
    # lines attributing it are no gift of their own, as they are not when the bulk files hold it.
    filed(con, 100)
    receipt(con, 100, "P1", "14000000", entity="ORG", name="AH CAPITAL MANAGEMENT")
    receipt(con, 100, "M1", "7000000", memo_code="X", back_ref="P1")
    receipt(con, 100, "M2", "7000000", memo_code="X", back_ref="P1")
    receipt(con, 100, "P2", "10000", line="SA17A")
    receipt(con, 100, "M3", "500", memo_code="X", back_ref="P2")

    build(con)

    assert recovered(con) == [
        (100, "P1", Decimal("14000000.00")),
        (100, "P2", Decimal("10000.00")),
    ]
    assert memo_parents(con) == [
        (100, "M1", False),
        (100, "M2", False),
        (100, "M3", False),
    ]


@pytest.mark.parametrize(
    ("entity", "line"),
    [
        # An itemized line's row from a committee (a Form 3X's 11(a)(i) holds individuals and
        # organizations; one that is neither is not added), and a row on a line the model does not
        # read: the parent is no row of `indiv`, so its lines stay the orphaned rule's to judge.
        ("COM", "SA11AI"),
        ("IND", "SA11C"),
    ],
)
def test_a_memo_line_is_still_a_gift_when_its_parent_is_a_row_the_recovery_does_not_add(
    con: duckdb.DuckDBPyConnection, entity: str, line: str
) -> None:
    filed(con, 100)
    receipt(con, 100, "P1", "10000", entity=entity, line=line)
    receipt(con, 100, "M1", "500", memo_code="X", back_ref="P1")

    build(con)

    assert recovered(con) == []
    assert memo_parents(con) == [(100, "M1", True)]


def test_a_memo_line_is_still_a_gift_when_its_parents_filing_is_left_to_the_bulk_files(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # An amendment the bulk files hold no row of, whose earlier filing they do
    # (`raw_receipt_skipped`): its rows are not recovered, so a parent no row of `indiv` has
    # leaves its lines the gift.
    filed(con, 100)
    filed(con, 101, form="F3XA", amends=100)
    bulk(con, 100, "A.1", "5", 4_000_000_000_000_000_001)
    receipt(con, 101, "P1", "10000")
    receipt(con, 101, "M1", "500", memo_code="X", back_ref="P1")

    build(con)

    assert recovered(con) == []
    assert memo_parents(con) == [(101, "M1", True)]


def test_a_memo_line_the_raw_filing_names_no_parent_for_has_no_say(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # No BACK_REF_TRAN_ID, one naming the line's own TRAN_ID (4 rows in 2024), one naming a row on
    # no Schedule A of the filing, and a line that is no memo line: the rule's verdict stands.
    filed(con, 100)
    receipt(con, 100, "M1", "500", memo_code="X")
    receipt(con, 100, "M2", "500", memo_code="X", back_ref="M2")
    receipt(con, 100, "M3", "500", memo_code="X", back_ref="NOWHERE")
    receipt(con, 100, "P1", "10000", line="SA11C")
    receipt(con, 100, "S1", "500", back_ref="P1")

    build(con)

    assert memo_parents(con) == []


def test_a_parent_is_read_on_the_memo_lines_own_filing_and_a_filing_that_is_not_read_has_none(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # A TRAN_ID is the filing's: another filing's row of that id is no parent, and a conduit's
    # filing, or one an amendment replaces, is not read.
    filed(con, 100)
    filed(con, 200)
    receipt(con, 200, "P1", "10000", line="SA11C")
    receipt(con, 100, "M1", "500", memo_code="X", back_ref="P1")
    filed(con, 300, committee=CONDUIT)
    receipt(con, 300, "P1", "10000", line="SA11C")
    receipt(con, 300, "M1", "500", memo_code="X", back_ref="P1")
    filed(con, 400)
    filed(con, 401, form="F3XA", amends=400)
    receipt(con, 400, "P1", "10000", line="SA11C")
    receipt(con, 400, "M1", "500", memo_code="X", back_ref="P1")

    build(con)

    assert memo_parents(con) == []


def test_the_pieces_fec_splits_a_filed_row_into_are_that_row_and_it_is_not_added_again(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-3158. American Crossroads's 30G (840858): one $10,000,000 line for Miriam Adelson, two
    # $5,000,000 rows in `indiv`, their TRAN_IDs the line's with S000 and S001. A joint gift is
    # split the same way, between the two givers.
    filed(con, 100)
    receipt(con, 100, "SA11.11382", "10000000")
    bulk(con, 100, "SA11.11382S000", "5000000", 4_000_000_000_000_000_001)
    bulk(con, 100, "SA11.11382S001", "5000000", 4_000_000_000_000_000_002, file="oth")

    build(con)

    assert recovered(con) == []
    # Each piece keeps its own amount and takes the line the row was filed on.
    for view in ("indiv", "oth"):
        assert con.execute(f"SELECT TRANSACTION_AMT, filed_code FROM {view}").fetchall() == [
            (Decimal("5000000.00"), "SA11AI")
        ]


def test_a_bulk_row_that_is_a_filed_row_of_its_own_is_no_piece_of_another(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # A filer's own TRAN_ID may end as FEC's pieces do: it is the row filed under it.
    filed(con, 100)
    receipt(con, 100, "A1", "7.00")
    receipt(con, 100, "A1S001", "5.00")
    bulk(con, 100, "A1S001", "5", 4_000_000_000_000_000_001)

    build(con)

    assert recovered(con) == [(100, "A1", Decimal("7.00"))]


def test_a_memo_line_is_no_gift_of_its_own_when_fec_split_its_parent_into_pieces(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    receipt(con, 100, "P1", "10000")
    receipt(con, 100, "M1", "500", memo_code="X", back_ref="P1")
    bulk(con, 100, "P1S000", "5000", 4_000_000_000_000_000_001)
    bulk(con, 100, "P1S001", "5000", 4_000_000_000_000_000_002)

    build(con)

    assert memo_parents(con) == [(100, "M1", False)]


def test_a_row_the_bulk_files_hold_under_a_filing_the_raw_filings_lack_is_not_added_again(
    con: duckdb.DuckDBPyConnection,
) -> None:
    # NEU-3158. FEC's daily archive lacks some amendments, so the original still counts while
    # `indiv` holds the amendment's rows: those of $200 or more before 2015, so the original's
    # smaller gifts are still the raw filing's to give.
    filed(con, 100)
    receipt(con, 100, "SA11AI.1", "2300.40")
    receipt(con, 100, "SA11AI.2", "50.00")
    receipt(con, 100, "M1", "500", memo_code="X", back_ref="SA11AI.1")
    bulk(con, 150, "sa11ai.1", "2300", 4_000_000_000_000_000_001)

    build(con)

    assert recovered(con) == [(100, "SA11AI.2", Decimal("50.00"))]
    # The bulk row is the other filing's, so it is left as it is.
    assert con.execute(
        "SELECT TRANSACTION_AMT, filed_code FROM indiv WHERE FILE_NUM = 150"
    ).fetchall() == [(Decimal("2300.00"), None)]
    assert memo_parents(con) == [(100, "M1", False)]


def test_the_pieces_of_a_row_under_a_filing_the_raw_filings_lack_are_that_row(
    con: duckdb.DuckDBPyConnection,
) -> None:
    filed(con, 100)
    receipt(con, 100, "SA11AI.1", "10000")
    bulk(con, 150, "SA11AI.1S000", "5000", 4_000_000_000_000_000_001)
    bulk(con, 150, "SA11AI.1S001", "5000", 4_000_000_000_000_000_002)

    build(con)

    assert recovered(con) == []


@pytest.mark.parametrize(
    ("number", "committee", "tran_id", "amount", "dated"),
    [
        (150, OTHER, "SA11AI.1", "90", "05122024"),  # another committee's
        (150, CMTE, "SA11AI.9", "90", "05122024"),  # another transaction
        (150, CMTE, "SA11AI.1", "91", "05122024"),  # the TRAN_ID used again, on another amount
        (150, CMTE, "SA11AI.1", "90", "04122024"),  # or on another day
        (200, CMTE, "SA11AI.1", "90", "05122024"),  # a filing the raw filings hold: its chain's
    ],
)
def test_a_bulk_row_that_is_another_transaction_leaves_the_raw_row_to_be_added(
    con: duckdb.DuckDBPyConnection,
    number: int,
    committee: str,
    tran_id: str,
    amount: str,
    dated: str,
) -> None:
    filed(con, 100)
    filed(con, 200, end=date(2024, 3, 31))
    receipt(con, 100, "SA11AI.1", "90.00")
    bulk(con, number, tran_id, amount, 4_000_000_000_000_000_001, committee=committee, dated=dated)

    build(con)

    assert recovered(con) == [(100, "SA11AI.1", Decimal("90.00"))]
