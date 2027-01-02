"""How a Massachusetts payment is read (state foundation spec §9, NEU-3143)."""

import csv
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import TypedDict

import duckdb
import pytest

from fundlens.states.ma import spending

LABELS = Path(__file__).parents[1] / "fixtures" / "spending" / "ma_purpose_labels_2024_2026.csv"

# The share of each sample's dollars the rules must place as the labels do, as the federal rules
# must of theirs (test_spending.py).
TARGET = Decimal("0.90")

# The labelled payments the rules place otherwise, purpose: (label, what the rules give). All are
# of the random draw: the rules were written with the other sample in view.
KNOWN_MISSES: dict[str, tuple[str, str]] = {
    "TRAVEL TO CAMPAIGN EVENT": ("travel", "events"),
    "PARKING FOR MEETING": ("travel", "events"),
    "HEALTHCARE": ("payroll", "other"),
    "WIRELESS BILL PAYMENT": ("administrative", "other"),
    "WESTBOROUGH POLICE FOUNDATION TICKET FOR FUNDRAISER": ("events", "fundraising"),
    "MEETING WITH DORCHESTER VOLUNTEER ORGANIZERS": ("events", "field"),
    "NONPROFIT FUNDRAISER": ("transfers_fees", "fundraising"),
    "BPD B3 HALLOWEEN HAUNTED HOUSE SUPPLIES": ("events", "administrative"),
    "SUPPORT OF ASSOCIATION RPAC FUNDRAISING ACTIVITY": ("transfers_fees", "fundraising"),
    "RETURN FROM FUNDRAISER": ("travel", "fundraising"),
    "BANK CLARIFIED THIS CHARGE IS FOR OPINION DIAGNOSTICS": ("polling_research", "other"),
    "OCTOBER 2025 HEALTH FAIR MAINTENANCE PAYMENT": ("events", "other"),
    "FACEBOOK CANDIDATE ADS": ("digital", "media"),
    "CHARGED TWICE FOR CHAMBER EVENT, SEE REFUND ON 3/5 DEPOSIT": ("events", "transfers_fees"),
    "FAIR BOOTH SUPPLIES": ("events", "administrative"),
    "DONATION TO SOUTH WEST PTO AT 80S BINGO FUNDRAISER": ("transfers_fees", "fundraising"),
    "ZOOM MONTHLY SERVICE FEE": ("administrative", "transfers_fees"),
    "COMMUNICATION APP MONTHLY FEE": ("administrative", "transfers_fees"),
    "MONTHLY CONSULTING FEE AND MONTHLY FUNDRAISING PERCENTAGE": ("consulting", "fundraising"),
    "IT": ("administrative", "other"),
    "SALEM NEWS SUBSCRIPTION FOR CURRENT EVENTS": ("administrative", "events"),
    "FOREIGN CURRENCY FEE": ("transfers_fees", "other"),
    "GAS": ("travel", "other"),
    "250TH PARADE SUPPLIES": ("events", "administrative"),
    "PAYMENT PROCESSOR": ("transfers_fees", "other"),
    "BOOTH AT DOWNTOWN DAYS": ("events", "other"),
    "MARKETING": ("media", "other"),
    "2025 ANNUAL APPEAL": ("transfers_fees", "other"),
    "DIGITAL PAYMENT SERVICES LINKED TO CAMPAIGN WEBSITE": ("transfers_fees", "digital"),
    "MAILLCHIMP": ("digital", "other"),
}


class Label(TypedDict):
    sample: str
    record_type: str
    clarified_purpose: str | None
    description: str | None
    dollars: Decimal
    spending_category: str


@cache
def labels() -> tuple[Label, ...]:
    """The measurement's labelled payments (ma-spending-2024.md M2)."""
    with LABELS.open(newline="") as file:
        return tuple(
            Label(
                sample=row["sample"],
                record_type=row["record_type"],
                clarified_purpose=row["clarified_purpose"] or None,
                description=row["description"] or None,
                dollars=Decimal(row["dollars"]),
                spending_category=row["spending_category"],
            )
            for row in csv.DictReader(file)
        )


@pytest.mark.parametrize(("sample", "size"), [("top_2024", 100), ("random_2025_2026", 194)])
def test_the_rules_place_a_samples_dollars_as_labelled(sample: str, size: int) -> None:
    mine = [label for label in labels() if label["sample"] == sample]
    misses: dict[str, tuple[str, str]] = {}
    right = Decimal(0)
    for label in mine:
        clarified, description = label["clarified_purpose"], label["description"]
        placed, _ = spending.category(label["record_type"], clarified, description, None)
        if placed == label["spending_category"]:
            right += label["dollars"]
        else:
            misses[clarified or description or ""] = (label["spending_category"], placed)

    assert len(mine) == size
    assert right / sum(label["dollars"] for label in mine) >= TARGET
    assert misses == (KNOWN_MISSES if sample == "random_2025_2026" else {})


@pytest.mark.parametrize(
    ("record_type", "clarified", "description", "payee", "expected"),
    [
        # The record type, whatever the purpose says.
        ("302", None, "Printing", None, "transfers_fees"),
        ("319", None, None, None, "transfers_fees"),
        # The clarified purpose, then the description where that places nothing.
        ("311", "Yard signs", "Catering", None, "mail"),
        ("311", "No subvendor reporting required", "Consulting", None, "consulting"),
        # Wording the federal rules misread, tried before them.
        ("311", "Ad for the political rally", None, None, "events"),
        ("311", "81041 IE PAC", None, None, "transfers_fees"),
        ("311", "Newspaper subscription", None, None, "administrative"),
        ("311", "See credit card report", None, None, "credit_card"),
        # Massachusetts' own wording, tried after them.
        ("301", None, "Signature drive", None, "field"),
        ("311", "VoteBuilder", None, None, "digital"),
        # A purpose that says nothing, to a committee, is a gift to it.
        ("311", None, "NA", "Committee to Elect an Example", "transfers_fees"),
    ],
)
def test_a_payment_is_placed_by_the_first_thing_that_says(
    record_type: str,
    clarified: str | None,
    description: str | None,
    payee: str | None,
    expected: str,
) -> None:
    assert spending.category(record_type, clarified, description, payee) == (
        expected,
        "purpose_rule",
    )


def test_a_payment_nothing_places_is_other() -> None:
    for purpose in (None, "NA", "ELECTRONIC PMT-WEB"):
        assert spending.category("311", purpose, None, "Example Widgets") == (
            "other",
            "unclassified",
        )


@pytest.mark.parametrize(
    ("clarified", "description", "expected"),
    [
        ("Transfer to savings", None, True),
        (None, "Opened a certificate of deposit", True),
        ("CD", None, True),
        ("Transfer to new bank account", None, True),
        ("Internal transfer", None, True),
        # Something else is named too.
        ("Transfer to savings", "Loan repayment", False),
        ("Transfer to federal account", "Savings", False),
        ("Savings account fee", "Transfer", False),
        # A savings bank's name alone moves nothing.
        ("Mortgage at a savings bank", None, False),
        (None, None, False),
    ],
)
def test_own_money_moved_is_told_by_its_wording(
    clarified: str | None, description: str | None, expected: bool
) -> None:
    assert spending.own_money(clarified, description) is expected


@pytest.mark.parametrize(
    ("clarified", "category", "reported", "expected"),
    [
        ("Printing - IE report filed 8/12/24", "media", False, True),
        ("Independent expenditure: mailing", "media", False, True),
        # By the amount, only what such spending buys.
        ("Postcards", "mail", True, True),
        ("Postcards", "mail", False, False),
        ("Catering", "events", True, False),
        # A gift, to an IE PAC or a candidate of the same amount.
        ("IE PAC - report filed", "transfers_fees", False, False),
        ("Donation", "transfers_fees", True, False),
    ],
)
def test_an_independent_expenditure_is_told_by_its_wording_or_its_reported_amount(
    clarified: str, category: str, reported: bool, expected: bool
) -> None:
    assert spending.independent(clarified, None, category, reported) is expected


def test_a_spenders_key_is_its_name_without_the_words_that_vary() -> None:
    key = spending.spender_key("Example Teachers' Political Action Committee of Massachusetts")

    assert key == spending.spender_key("EXAMPLE TEACHERS PAC") == "EXAMPLE TEACHERS"
    assert spending.spender_key("The Committee") is None
    assert spending.spender_key(None) is None


@pytest.mark.parametrize(
    ("raw", "stripped", "key"),
    [
        ("POS PURCHASE Example Cafe", "EXAMPLE CAFE", "EXAMPLE CAFE"),
        ("SQ *EXAMPLE CAFE", "EXAMPLE CAFE", "EXAMPLE CAFE"),
        ("Example Widgets LLC - US CARD PURCHASE", "EXAMPLE WIDGETS LLC", "EXAMPLE WIDGETS"),
        # A payment service is the payee only when it is all there is.
        ("PAYPAL *EXAMPLE CAFE", "EXAMPLE CAFE", "EXAMPLE CAFE"),
        ("PayPal", "PAYPAL", "PAYPAL"),
        # Only the bank's words name no payee; a bank by name is one.
        ("WITHDRAWAL", "WITHDRAWAL", None),
        ("MONTHLY FEE FROM 01/01/2024", "MONTHLY FEE FROM 01/01/2024", None),
        ("Exampleton Savings Bank", "EXAMPLETON SAVINGS BANK", "EXAMPLETON SAVINGS BANK"),
        (None, None, None),
    ],
)
def test_a_payees_key_is_its_name_without_the_banks_wording(
    raw: str | None, stripped: str | None, key: str | None
) -> None:
    assert spending.strip_bank_wording(raw) == stripped
    assert spending.payee_key(stripped) == key


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("SAM SAMPLE", ("SAM", "SAMPLE")),
        ("SAMPLE, SAM Q.", ("SAM", "SAMPLE")),
        ("DR. SAM SAMPLE JR", ("SAM", "SAMPLE")),
        # A firm's word, a digit, or too few or too many words.
        ("SAMPLE PRINTING", None),
        ("SAM SAMPLE 02199", None),
        ("SAMPLE", None),
        ("SAM Q R S SAMPLE", None),
        (None, None),
    ],
)
def test_a_name_that_could_be_a_persons_is_split_into_its_first_and_last(
    name: str | None, expected: tuple[str, str] | None
) -> None:
    split = spending.person_name(name)

    assert (None if split is None else (split["first"], split["last"])) == expected


def test_the_rules_are_duckdb_functions_that_see_a_null() -> None:
    with duckdb.connect() as con:
        spending.register(con)
        [row] = con.execute(
            "SELECT ma_spending_category('311', NULL, 'Yard signs', NULL).category,"
            " ma_own_money(NULL, 'CD'), ma_independent(NULL, NULL, 'mail', true),"
            " ma_spender_key('Example PAC'), ma_strip_bank_wording(NULL), ma_payee_key(NULL),"
            " ma_person_name(NULL), ma_person_name('SAM SAMPLE').last"
        ).fetchall()

    assert row == ("mail", True, True, "EXAMPLE", None, None, None, "SAMPLE")
