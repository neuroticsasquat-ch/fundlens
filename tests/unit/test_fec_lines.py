"""`fec_line`: the Form 3/3X line FEC files each transaction type on (NEU-2193), or the line the
filer's `TRAN_ID` names (NEU-2276); `placed_line`: the line the committee's raw filing puts the row
on, where one is read (NEU-2404)."""

from collections.abc import Callable, Iterator

import duckdb
import pytest

from fundlens.fec import lines

type FecLine = Callable[..., str | None]

NON_CONTRIBUTION_MEMO = "* NON-CONTRIBUTION ACCOUNT; EARMARKED CONTRIBUTION: SEE BELOW"


@pytest.fixture(scope="module")
def con() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect() as connection:
        lines.register(connection)
        yield connection


@pytest.fixture
def fec_line(con: duckdb.DuckDBPyConnection) -> FecLine:
    def line(
        transaction_type: str | None,
        committee_type: str | None,
        memo_text: str | None = None,
        tran_id: str | None = None,
    ) -> str | None:
        [(placed,)] = con.execute(
            "SELECT fec_line(?::VARCHAR, ?::VARCHAR, ?::VARCHAR, ?::VARCHAR)",
            [transaction_type, committee_type, memo_text, tran_id],
        ).fetchall()
        return placed

    return line


type PlacedLine = Callable[..., str | None]


@pytest.fixture
def placed_line(con: duckdb.DuckDBPyConnection) -> PlacedLine:
    def line(
        transaction_type: str | None,
        committee_type: str | None,
        filed: str | None,
        memo_text: str | None = None,
        tran_id: str | None = None,
    ) -> str | None:
        [(placed,)] = con.execute(
            "SELECT placed_line(?::VARCHAR, ?::VARCHAR, ?::VARCHAR, ?::VARCHAR, ?::VARCHAR)",
            [transaction_type, committee_type, memo_text, tran_id, filed],
        ).fetchall()
        return placed

    return line


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "line"),
    [
        # A national party's convention, headquarters and recount accounts, and their refunds.
        ("30", "Y", "party account 30"),
        ("31T", "Y", "party account 31"),
        ("32E", "Y", "party account 32"),
        ("40Y", "Y", "party account 30"),
        ("41Y", "Y", "party account 31"),
        ("42Y", "Y", "party account 32"),
        # Receipts that are no individual's contribution on line 11(a)(i).
        ("18U", "X", "11(c) unregistered committee"),
        ("18G", "W", "12 transfers"),
        ("16G", "H", "13 loans"),
        ("19", "I", "electioneering"),
        # Line 11(a)(i), a candidate's own gift, and their refunds.
        ("15", "H", "11(a)(i)"),
        ("15E", "Q", "11(a)(i)"),
        # A 24I, which most filers write on their own receipt of an earmark (NEU-2203), at a
        # hybrid PAC too unless its memo says otherwise (below).
        ("24I", "O", "11(a)(i)"),
        ("24I", "W", "11(a)(i)"),
        ("24I", "V", "11(a)(i)"),
        ("15C", "S", "11(d) candidate"),
        ("22Y", "Y", "20 refunds"),
        # A hybrid PAC's non-contribution account (NEU-2192); a 10 or 20Y anywhere else is not one.
        ("10", "V", "non-contribution account"),
        ("10J", "W", "non-contribution account"),
        ("20Y", "W", "non-contribution account"),
        ("10", "O", "11(a)(i)"),
        ("20Y", "O", "20 refunds"),
        # A type the rule does not place.
        ("15J", "Q", None),
        (None, "Q", None),
    ],
)
def test_each_transaction_type_is_on_the_line_fec_files_it_on(
    fec_line: FecLine, transaction_type: str | None, committee_type: str | None, line: str | None
) -> None:
    assert fec_line(transaction_type, committee_type) == line


def test_a_10_to_a_committee_of_no_known_type_is_line_11ai(fec_line: FecLine) -> None:
    assert fec_line("10", None) == "11(a)(i)"


@pytest.mark.parametrize(
    ("committee_type", "memo_text", "line"),
    [
        # A hybrid PAC files a 24I on line 17 for its non-contribution account under this memo,
        # and on 11(a)(i) without it, whatever its type: 2024's W committees did the first and
        # 2026's the second (NEU-2207).
        ("W", NON_CONTRIBUTION_MEMO, "non-contribution account"),
        ("V", NON_CONTRIBUTION_MEMO.lower(), "non-contribution account"),
        ("W", "* EARMARKED CONTRIBUTION: SEE BELOW", "11(a)(i)"),
        ("V", None, "11(a)(i)"),
        # The account is a hybrid PAC's alone.
        ("O", NON_CONTRIBUTION_MEMO, "11(a)(i)"),
    ],
)
def test_a_hybrid_pacs_24i_is_its_non_contribution_accounts_when_its_memo_says_so(
    fec_line: FecLine, committee_type: str, memo_text: str | None, line: str
) -> None:
    assert fec_line("24I", committee_type, memo_text) == line


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "memo_text", "line"),
    [
        # A 10 or 10J whose memo begins with the account's name, in any of its filed spellings, is
        # the account's whatever the committee's type in the cycle's `cm` (NEU-2400): 2024's types
        # DemocracyFirst PAC Q, and it filed its line-17 gifts so.
        ("10", "O", "NON-CONTRIBUTION ACCOUNT", "non-contribution account"),
        ("10", "O", NON_CONTRIBUTION_MEMO, "non-contribution account"),
        ("10", "Q", "NON CONTRIBUTION ACCOUNT", "non-contribution account"),
        (
            "10",
            "N",
            "NONCONTRIBUTION ACCOUNT - EARMARKED THROUGH ACTBLUE",
            "non-contribution account",
        ),
        ("10J", "Q", "non-contribution account", "non-contribution account"),
        ("10", None, "NON-CONTRIBUTION ACCOUNT", "non-contribution account"),
        # A memo that names the account later on is not the filer marking the row.
        ("10", "Q", "* EARMARKED CONTRIBUTION: SEE BELOW NON-CONTRIBUTION ACCOUNT", "11(a)(i)"),
        ("10", "O", None, "11(a)(i)"),
    ],
)
def test_a_10_whose_memo_names_the_account_is_its_at_any_committee(
    fec_line: FecLine,
    transaction_type: str,
    committee_type: str | None,
    memo_text: str | None,
    line: str,
) -> None:
    assert fec_line(transaction_type, committee_type, memo_text) == line


def test_the_memo_matters_only_for_a_10_or_a_24i(fec_line: FecLine) -> None:
    assert fec_line("15", "W", NON_CONTRIBUTION_MEMO) == "11(a)(i)"
    assert fec_line("15", "O", "NON-CONTRIBUTION ACCOUNT") == "11(a)(i)"


@pytest.mark.parametrize(
    ("tran_id", "line"),
    [
        # A super PAC's 10 or a party's 15 on another line, as the filer's software names it in the
        # ID (NEU-2276): RSLC PAC's gifts from the Republican State Leadership Committee are SA11C.
        ("SA11B.0042", "11(b) party committees"),
        ("SA11C001", "11(c) other committees"),
        ("SA12.7", "12 transfers"),
        ("SA13.1", "13 loans"),
        ("SA14.1", "14 other receipts"),
        ("SA15.1", "15 other receipts"),
        ("SA16.1", "16 other receipts"),
        ("SA17.4313", "17 other receipts"),
        ("SASL.001", "Schedule L Levin funds"),
        # Line 11(a)(i), in either spelling; Form 3P's individuals' line 17(a); 11(d), a candidate's
        # own; an ID naming no line; none at all. Each leaves the type's line.
        ("SA11AI.00030", "11(a)(i)"),
        ("SA11A1.00030", "11(a)(i)"),
        ("SA17A.00312", "11(a)(i)"),
        ("SA11D.001", "11(a)(i)"),
        ("A1B2C3", "11(a)(i)"),
        ("sa17.4313", "11(a)(i)"),
        (None, "11(a)(i)"),
    ],
)
def test_a_tran_id_naming_another_line_puts_the_row_on_it(
    fec_line: FecLine, tran_id: str | None, line: str
) -> None:
    assert fec_line("10", "O", None, tran_id) == line
    assert fec_line("15", "Y", None, tran_id) == line


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "memo_text", "line"),
    [
        # A candidate's own gift, a refund and a type the type rule does not place: the ID's line.
        ("15C", "H", None, "17 other receipts"),
        ("22Y", "O", None, "17 other receipts"),
        ("15J", "Q", None, "17 other receipts"),
        # Every other line a type names stands: a party account's, a hybrid PAC's non-contribution
        # account (whose 24Is are on line 17), a loan's.
        ("31", "Y", None, "party account 31"),
        ("10", "V", None, "non-contribution account"),
        ("24I", "W", NON_CONTRIBUTION_MEMO, "non-contribution account"),
        ("16G", "H", None, "13 loans"),
    ],
)
def test_the_tran_id_places_only_rows_the_type_puts_on_a_counted_line_or_none(
    fec_line: FecLine,
    transaction_type: str,
    committee_type: str,
    memo_text: str | None,
    line: str,
) -> None:
    assert fec_line(transaction_type, committee_type, memo_text, "SA17.4313") == line


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "memo_text"),
    [
        # A cost coming back to the committee, no gift (NEU-2402): the IRS's payroll-tax refunds to
        # the Georgia Federal Elections Committee, typed 15, and 2024's vendor and expense refunds,
        # typed 10, as filed.
        ("15", "Y", "PAYROLL TAX REFUND"),
        ("15", "Y", "payroll tax refund."),
        ("10", "O", "VENDOR REFUND"),
        ("10", "O", "21-22 MEDIA REFUND"),
        ("10", "Q", "REFUNDED EXPENSE"),
        ("10", "O", "REIMBURSEMENT FOR DOMAIN PURCHASE"),
        ("10", "O", "REFUND OF FEES CHARGED ON 9/30/24 TRANSACTION (2 OF 2)"),
        ("10", "O", "THIS WAS A REFUND OF A 2024 CYCLE EXPENSE, AND SHOULD HAVE BEEN REPORTED"),
        ("15", "Q", "REFUND OF DISBURSEMENT MADE IN ERROR FROM 04/17/2024"),
        ("15", "Y", "STATE TAX REBATE"),
        # A type the type rule does not place.
        (None, "Y", "PAYROLL TAX REFUND"),
    ],
)
def test_a_receipt_whose_memo_names_a_cost_coming_back_is_on_line_15(
    con: duckdb.DuckDBPyConnection,
    fec_line: FecLine,
    transaction_type: str | None,
    committee_type: str,
    memo_text: str,
) -> None:
    assert fec_line(transaction_type, committee_type, memo_text) == "15 other receipts"
    [(returned,)] = con.execute("SELECT returned_cost(?::VARCHAR)", [memo_text]).fetchall()
    assert returned is True


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "memo_text", "line"),
    [
        # A gift the committee refunded later, or will: 2024's commonest refund memos.
        ("15", "H", "CONTRIBUTION REFUNDED", "11(a)(i)"),
        ("15", "P", "REFUND TO BE ISSUED", "11(a)(i)"),
        ("15E", "P", "* EARMARKED CONTRIBUTION: SEE BELOW CONTRIBUTION REFUNDED", "11(a)(i)"),
        ("15", "N", "REFUNDED $2900.00 ON 04/11/2023", "11(a)(i)"),
        ("15", "Y", "SEE REFUND LINE 28", "11(a)(i)"),
        # A fee or charge refunded to the giver is the giver's.
        ("15E", "H", "REFUND OF PROCESSING FEE BY CONDUIT. TOTAL EARMARKED THROUGH", "11(a)(i)"),
        ("15", "H", "REFUND OF INCORRECT CHARGE", "11(a)(i)"),
        # A refund by the committee, a non-contribution account's row and a candidate's own money
        # keep their lines.
        ("22Y", "Y", "REFUND OF EXPENSE REIMBURSEMENT", "20 refunds"),
        ("10", "V", "VENDOR REFUND", "non-contribution account"),
        ("10", "O", "NON-CONTRIBUTION ACCOUNT: MEDIA REFUND", "non-contribution account"),
        ("15C", "H", "TAX REFUND", "11(d) candidate"),
        ("31", "Y", "VENDOR REFUND", "party account 31"),
    ],
)
def test_a_memo_naming_a_refund_alone_leaves_the_types_line(
    fec_line: FecLine,
    transaction_type: str,
    committee_type: str,
    memo_text: str,
    line: str,
) -> None:
    assert fec_line(transaction_type, committee_type, memo_text) == line


def test_a_tran_id_naming_another_line_outranks_the_memo(fec_line: FecLine) -> None:
    assert fec_line("15", "Y", "PAYROLL TAX REFUND", "SA17.4313") == "17 other receipts"
    assert fec_line("15", "Y", "PAYROLL TAX REFUND", "SA11AI.0001") == "15 other receipts"


@pytest.mark.parametrize(
    ("filed", "line"),
    [
        ("SA11AI", "11(a)(i)"),
        ("SA11A1", "11(a)(i)"),
        ("SA11B", "11(b) party committees"),
        ("SA11C", "11(c) other committees"),
        ("SA12", "12 transfers"),
        ("SA13", "13 loans"),
        ("SA14", "14 other receipts"),
        ("SA15", "15 other receipts"),
        ("SA16", "16 other receipts"),
        ("SA17", "17 other receipts"),
        ("SASL1A", "Schedule L Levin funds"),
        # A line `fec_line` has no name for.
        ("SA11D", None),
        ("SA17A", None),
        ("SA21", None),
        (None, None),
    ],
)
def test_a_filed_line_is_named_as_fec_line_names_a_line(
    con: duckdb.DuckDBPyConnection, filed: str | None, line: str | None
) -> None:
    assert con.execute("SELECT filed_line(?::VARCHAR)", [filed]).fetchall() == [(line,)]


@pytest.mark.parametrize(
    ("transaction_type", "committee_type", "memo_text", "filed", "line"),
    [
        # DemocracyFirst PAC's two type-10 rows (NEU-2404): memo REFUNDED EXPENSE, a committee `cm`
        # types Q, filed on line 17. fec_line put them on 11(a)(i), then 15.
        ("10", "Q", "REFUNDED EXPENSE", "SA17", "17 other receipts"),
        ("10", "Q", None, "SA17", "17 other receipts"),
        # Another filer's 10 on line 11(c), which a type-10 rule could not tell from a gift.
        ("10", "O", None, "SA11C", "11(c) other committees"),
        ("15", "Y", None, "SA12", "12 transfers"),
        # The filed line moves a row onto 11(a)(i) as readily as off it.
        ("30", "Y", None, "SA11AI", "11(a)(i)"),
        ("10", "V", None, "SA11AI", "11(a)(i)"),
        ("15", "H", "PAYROLL TAX REFUND", "SA11AI", "11(a)(i)"),
        ("18U", "X", None, "SA11AI", "11(a)(i)"),
        # A refund's or a candidate's own money's line stands where 11(a)(i) is filed too:
        # `committee_cycle` reads `refunds` off the first.
        ("22Y", "Y", None, "SA11AI", "20 refunds"),
        ("15C", "H", None, "SA11AI", "11(d) candidate"),
        ("15", "H", None, "SA11AI", "11(a)(i)"),
        # A hybrid PAC's non-contribution account is filed on line 17.
        ("10", "V", None, "SA17", "non-contribution account"),
        ("20Y", "W", None, "SA17", "non-contribution account"),
        ("10", "Q", "NON-CONTRIBUTION ACCOUNT", "SA17", "non-contribution account"),
        # But not on another line.
        ("10", "V", None, "SA11C", "11(c) other committees"),
        # A refund filed on line 17 is no individual's refund.
        ("22Y", "Y", None, "SA17", "17 other receipts"),
        # A line with no name leaves fec_line standing, as no raw filing at all does.
        ("10", "Q", None, "SA17A", "11(a)(i)"),
        ("10", "V", None, "SA11D", "non-contribution account"),
        ("10", "Q", None, None, "11(a)(i)"),
        ("30", "Y", None, None, "party account 30"),
        ("15J", "Q", None, None, None),
    ],
)
def test_where_a_raw_filing_is_read_the_line_it_names_is_the_rows_line(
    placed_line: PlacedLine,
    transaction_type: str,
    committee_type: str,
    memo_text: str | None,
    filed: str | None,
    line: str | None,
) -> None:
    assert placed_line(transaction_type, committee_type, filed, memo_text) == line


def test_the_filed_line_outranks_a_tran_id_naming_another_line(placed_line: PlacedLine) -> None:
    assert placed_line("10", "O", "SA11AI", None, "SA17.4313") == "11(a)(i)"
    assert placed_line("10", "O", None, None, "SA17.4313") == "17 other receipts"
