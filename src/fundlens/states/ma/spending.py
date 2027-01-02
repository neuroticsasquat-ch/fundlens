"""How a Massachusetts payment is read (state foundation spec §9, NEU-3143): its category, whether
it is the committee's own money moved (CONTEXT.md) or an independent expenditure, its payee's name
without the bank's wording, and whether that name is a person's.

The rules are those of the measurement (`docs/measurements/ma-spending-2024.md`, NEU-3142), their
patterns unchanged. They are Massachusetts' own, tried around the federal purpose rules
(`transform.spending`), so no federal figure moves. They are scored on
`tests/fixtures/spending/ma_purpose_labels_2024_2026.csv`; `tests/unit/test_ma_spending.py` asserts
the score and lists the misses. A pattern added or changed is a measured change: the test says what
it moved.

Every function is pure. `register` makes them DuckDB functions, which the silver SQL asks once per
distinct input, not once per row.
"""

import re
from typing import Final

import duckdb
from duckdb.func import FunctionNullHandling

from fundlens.resolve.normalize import organization_key
from fundlens.transform.spending import (
    CATEGORY_TYPE,
    Category,
    CategorySource,
    normalize_purpose,
    purpose_category,
)

# 1. The category.

# Tried before the federal rules: wording they misread. A None category says nothing was bought,
# and leaves the row to what is tried next.
_BEFORE: Final[list[tuple[Category | None, str]]] = [
    # The bank's wording, which the federal rules read as `digital`.
    (None, r"^ELECTRONIC PMT-? ?WEB$"),
    ("credit_card", r"^SEE (CREDIT CARD|CC)\b|\bCC (PAYMENT|REPORT|BILL|STATEMENT)\b"),
    ("transfers_fees", r"\bPAC (CONTRIBUTION|DONATION)S?\b|\bIE PAC\b"),
    ("administrative", r"\bNEWS ?PAPERS? SUBSCRIPTIONS?\b"),
    ("events", r"\bRALLY\b"),
]
# Tried where the federal rules place nothing.
_AFTER: Final[list[tuple[Category, str]]] = [
    (
        "transfers_fees",
        r"\bLOANS?\b|\bCERTIFICATES? OF DEPOSIT\b|\bMONEY MARKET\b|\bSAVINGS\b|\bCDS?\b",
    ),
    (
        "transfers_fees",
        r"\b(ATM|TXN|MAINTENANCE|OVERDRAFT|DORMANCY|INACTIVITY|FUNDS|RETD|NSF|MONTHLY|WIRE)"
        r" FEES?\b",
    ),
    (
        "transfers_fees",
        r"\bMONTHLY FEE BUSINESS\b|\bANALYSIS ACTIVITY\b|\bCHECK IMAGES\b|\bPAPER STATEMENT\b",
    ),
    (
        "transfers_fees",
        r"\bOVERDRAFT\b|\b(CHECKS?|CK|ITEM|DEPOSIT) (RETURNED|RETD|RETURN)\b"
        r"|\bRETURNED (CHECK|ITEM|DEPOSIT)",
    ),
    # A gift, to a charity or a campaign, often named only by the recipient's filer number, its
    # election or its office.
    (
        "transfers_fees",
        r"\bSPONSOR(S|SHIPS?|ED|ING)?\b|\bCHARIT(Y|ABLE)\b|\bSCHOLARSHIPS?\b|\bCOORDINATED\b",
    ),
    (
        "transfers_fees",
        r"\b(OCPF|CPF) ?(ID)? ?(#|M-)? ?\d|^#? ?\d{5}$"
        r"|^(20\d\d )?(MA )?(PRIMARY|GENERAL)( ELECTION)?$",
    ),
    ("transfers_fees", r"^(STATE )?(SENATE|SENATOR|REP|REPRESENTATIVE|HOUSE|MAYOR)$"),
    (
        "field",
        r"\bSIGNATURES?\b|\bPETITIONS?\b|\bCALLING\b|\bROBO ?-?CALLS?\b"
        r"|\bVOTER (ID|OUTREACH|EDUCATION)\b",
    ),
    (
        "digital",
        r"\bVOTE ?BUILDER\b|\bVAN\b|\bVOTER LISTS?\b|\bFACEBOOK\b|\bINSTAGRAM\b|\bDOMAIN\b"
        r"|\bCLOUD\b",
    ),
    (
        "mail",
        r"\bPOST ?CARDS?\b|\bSTAMPS?\b|\bPALM ?CARDS?\b|\bLITERATURE\b|\bFL[IY]ERS?\b"
        r"|\bDOOR ?HANGERS?\b",
    ),
    (
        "mail",
        r"\bSTICKERS?\b|\bBROCHURES?\b|\bBANNERS?\b"
        r"|\b(BUSINESS|HOLIDAY|CHRISTMAS|THANK YOU) CARDS?\b|\bGRAPHICS?\b",
    ),
    ("media", r"\bPRODUCTION\b|\bPHOTO(S|GRAPHY|GRAPHER)?\b"),
    (
        "events",
        r"\bCONVENTION\b|\bDINNERS?\b|\bBREAKFAST\b|\bBRUNCH\b|\bLUNCH(EON|ES)?\b|\bFOODS?\b"
        r"|\bBEVERAGES?\b",
    ),
    (
        "events",
        r"\bREFRESHMENTS?\b|\bRECEPTION\b|\bPART(Y|IES)\b|\bCELEBRATION\b|\bBANQUET\b|\bGALA\b"
        r"|\bCOOK ?OUT\b",
    ),
    (
        "events",
        r"\bPARADE\b|\bTOURNAMENT\b|\bGOLF\b|\bHALL\b|\bINAUGURA\w*|\bPIZZA\b|\bMEALS?\b"
        r"|\bCOFFEE\b|\bTICKETS?\b",
    ),
    ("consulting", r"\bCAMPAIGN MANAGEMENT\b|\bPUBLIC RELATIONS\b|\bPR SERVICES\b"),
    (
        "payroll",
        r"\bSTAFF(ING|ER)?\b|\bMANAGER\b"
        r"|\bCAMPAIGN (WORK|WORKERS?|COORDINATOR|AIDE|ASSISTANT)\b",
    ),
    ("payroll", r"\bINTERNS?\b|\bFELLOW\b|\bBONUS\b|\bSTIPEN\b"),
    (
        "administrative",
        r"\bDUES\b|\bMEMBERSHIPS?\b|\bSTORAGE\b|\bCELL\b|\bWI-?FI\b|\bLEASE\b|\bINK\b"
        r"|\bP\.?O\.? ?BOX\b|\bNEWS ?PAPERS?\b",
    ),
]
BEFORE: Final[list[tuple[Category | None, re.Pattern[str]]]] = [
    (placed, re.compile(pattern)) for placed, pattern in _BEFORE
]
AFTER: Final[list[tuple[Category, re.Pattern[str]]]] = [
    (placed, re.compile(pattern)) for placed, pattern in _AFTER
]

# The record types that are themselves a category: a bank fee, a contribution to a committee, a
# candidate loan repaid and a card processor's fee. The rest say how a payment was reported.
RECORD_TYPES: Final[dict[str, Category]] = {
    "302": "transfers_fees",
    "303": "transfers_fees",
    "310": "transfers_fees",
    "319": "transfers_fees",
}

# A payment whose purpose says nothing, to a committee, is a contribution to it.
COMMITTEE: Final = re.compile(r"\b(COMMITTEE|COMMITEE|CMTE|CTE)\b|COMMITTE")


def _read(text: str | None) -> Category | None:
    """The category one text names, or None."""
    if text is None:
        return None
    normalized = normalize_purpose(text)
    for placed, pattern in BEFORE:
        if pattern.search(normalized):
            return placed
    if (federal := purpose_category(text)) is not None:
        return federal
    for placed, pattern in AFTER:
        if pattern.search(normalized):
            return placed
    return None


def category(
    record_type: str | None, clarified: str | None, description: str | None, payee: str | None
) -> tuple[Category, CategorySource]:
    """A payment's spending category and its `category_source`: its record type's, else what its
    `Clarified_Purpose` names, else its `Description`, else a gift when its payee is a committee,
    else `other`."""
    placed = RECORD_TYPES.get(record_type or "") or _read(clarified) or _read(description)
    if placed is None and payee is not None and COMMITTEE.search(payee.upper()):
        placed = "transfers_fees"
    return ("other", "unclassified") if placed is None else (placed, "purpose_rule")


# 2. The committee's own money, moved and not spent.

_SAVINGS = re.compile(
    r"\b(MONEY MARKET|MMA|SAVINGS?|CDS?|COD|CERTIFICATES? (OF )?DEPOSITS?"
    r"|STATEMENT CERTIFICATES?)\b"
)
_MOVED = re.compile(
    r"\b(TRANSFER\w*|TRANFER|XFER|OPEN(ED|ING)?|PURCHASE|FUNDS?|FUNDING|MOVED|DEPOSITS?|DEPOSITED"
    r"|REDEPOSIT)\b"
)
_ONLY_A_CD = re.compile(r"^(TO )?(NEW )?CDS?$")
_NEW_ACCOUNT = re.compile(
    r"\b(NEW|OLD|CLOS\w+|SWITCH\w+|CHANGED)\b.*\b(BANKS?|ACCOUNTS?|ACCT)\b"
    r"|\b(BANKS?|ACCOUNTS?|ACCT)\b.*\b(NEW|CLOS\w+)\b"
)
_TO_A_BANK = re.compile(
    r"\bTRANSF?ER\w*\b.*\bTO\b.*\b(BANK|TRUST|CREDIT UNION)\b"
    r"|\bINTERNAL (BANK )?(ACCOUNT )?TRANSFER\b"
)
_NOT_OWN = re.compile(
    r"\bLOANS?\b|\bDONAT\w*|\bCONTRIBUT\w*|\bREFUND\w*|\bFED(ERAL)?( PAC| ACCOUNT)?\b(?! CREDIT)"
    r"|\bREPAY\w*|\bFEES?\b|\bCHECKS? ORDER\w*|\bNEW CHECKS?\b|\bPERSONAL\b"
)


def own_money(clarified: str | None, description: str | None) -> bool:
    """Whether a bank payment's wording says it went to the committee itself: into its savings, or
    to its new account. Wording that also names a loan, gift, refund, fee or federal account never
    does."""
    texts = [normalize_purpose(text or "") for text in (clarified, description)]
    if any(_NOT_OWN.search(text) for text in texts):
        return False
    return any(
        _ONLY_A_CD.match(text)
        or (_MOVED.search(text) and (_SAVINGS.search(text) or _NEW_ACCOUNT.search(text)))
        or _TO_A_BANK.search(text)
        for text in texts
    )


# 3. An independent expenditure, which the committee also reports as one.

_INDEPENDENT = re.compile(
    r"\b(IE|(INDEPENDENT|IND\.?) EXP\w*)\b"
    r".*\b(REPORT\w*|CAMPAIGN|WORK|MAIL\w*|SPENDING|SUPPORT\w*)\b"
    r"|\bREPORTS?\b.*\b(IE|INDEPENDENT EXP\w*)\b|\bFOR IE\b|\bINDEPENDENT EXPENDITURES?:"
)
# What such a payment buys. By the amount alone, a $500 gift to a candidate would match too.
INDEPENDENT_CATEGORIES: Final[frozenset[Category]] = frozenset(
    {"media", "digital", "mail", "field", "polling_research"}
)


def independent(
    clarified: str | None, description: str | None, category: str, reported: bool
) -> bool:
    """Whether a bank payment is an independent expenditure: its wording says so, or its category
    is one such spending buys and `reported`, whether the committee's own IE or EC report has its
    amount. A gift to an IE PAC is not one."""
    if category == "transfers_fees":
        return False
    wording = " | ".join(normalize_purpose(text or "") for text in (clarified, description))
    return bool(_INDEPENDENT.search(wording)) or (reported and category in INDEPENDENT_CATEGORIES)


# The words of a committee's name that its reports as a spender leave out or vary.
_VARYING: Final = frozenset(
    "THE OF ON AND COMMITTEE COMM POLITICAL POL ACTION PAC MASSACHUSETTS MA MASS INTL"
    " INTERNATIONAL EDUCATION ED WORKERS".split()
)


def spender_key(name: str | None) -> str | None:
    """A committee's name without its varying words, which finds the committee behind a name on an
    `outside_spending` report; None when nothing is left."""
    key = organization_key(re.sub(r"['’]", "", name or "")) or ""
    return " ".join(word for word in key.split() if word not in _VARYING) or None


# 4. The payee's name.

# The bank's wording before a payee's name, and after it. `PAYPAL` or `VENMO` alone is the payee.
_BANK_PREFIX = re.compile(
    r"^(WT (DR|FED\S*)|ACH (OFFSET|DEBIT|PMT|WITHDRAWAL)|BEB WT DR|POS (PURCHASE|WITHDRAWAL|DEBIT)"
    r"|POINT OF SALE (WITHDRAWAL|DEBIT|PURCHASE)"
    r"|(PREAUTHORIZED|EXTERNAL|ELECTRONIC|ONLINE|ATM POS|ATM) (WITHDRAWAL|DEBIT|PMT|PAYMENT)"
    r"|DBT (PURCHASE|CRD)|DEBIT (CARD )?(PURCHASE|CARD)|CHECK ?CARD( PURCHASE)?|CARD PURCHASE"
    r"|BILL PAYMENT|TST|SQ|SP|PY|(PAYPAL|VENMO|ZELLE( TO)?)(?=[\s\-:*]+\S))\b[\s\-:*]*"
)
_BANK_SUFFIX = re.compile(
    r"[\s\-]*(( [A-Z]{2})? US CARD PURCHASE|ACH PMT|ACH WITHDRAWAL|EXTERNAL WITHDRAWAL"
    r"|POS PURCHASE|US CARD PURCHAS\w*)$"
)
# A name of these words alone names no payee. They vary with the date, so a list of keys would
# never be complete.
_BANK_WORDS = re.compile(
    r"^((MONTHLY|MAINT(ENANCE)?|PAPER|STATEMENT|SERVICE|SVC|SRVC|CHARGES?|CHG|FEES?|INACTIVITY"
    r"|ACCT|ACCOUNT|ACOUNT|ANALYSIS|ACTIVITY|WIRE|TRANSFERS?|XFER|WITHDRAWALS?|WITHDRAWL|WITHDRWL"
    r"|DEBITS?|CREDITS?|CARD|CHECKS?|CHECKING|SAVINGS|CASH|ATM|OVERDRAFT|OD|CONSECUTIVE|DAY"
    r"|IMAGES?|RETURNED|RETURN|ITEMS?|DEPOSIT(ED)?|INTL|INTERNATIONAL|FOREIGN|TXN|TRANSACTION"
    r"|ASSESSED|INTERNAL|EXTERNAL|ONLINE|ELECTRONIC|PREAUTHORIZED|POS|PURCHASE|PAYMENTS?|PMT|MEMO"
    r"|ADVICE|MISC(ELLANEOUS)?|NONE|NA|UNKNOWN|ILLEGIBLE|NOT|LISTED|BANK|MERCHANT|MERCH|OUTGOING"
    r"|DOMESTIC|BUSINESS|DORMANT|STOP|ORDER|COUNTER|CLOSE|CLOSED|CLOSING|CLOSEOUT|NEW|OUT|OF|TO"
    r"|FROM|FOR|BY|THE|AND|ON|ACH|WEB|BALANCE|MINIMUM|LOW|EXCESS|FUNDS?|REIMBURSEMENT|CUSTOMER"
    r"|TELLER|PHONE|\d+|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)( |$))+$"
)


def strip_bank_wording(name: str | None) -> str | None:
    """A payee's name, upper-cased, without the bank's wording around it; None when nothing is
    left."""
    text = " ".join((name or "").upper().replace("*", " ").split())
    for _ in range(3):
        stripped = _BANK_SUFFIX.sub("", _BANK_PREFIX.sub("", text)).strip()
        if stripped == text:
            break
        text = stripped
    return text or None


def payee_key(stripped: str | None) -> str | None:
    """The payee key of a stripped name; None when it is only the bank's words, and so names no
    payee."""
    key = organization_key(stripped)
    return None if key is None or _BANK_WORDS.match(key) else key


# 5. Whether the name is a person's. A word of a firm's or a committee's name, and a person's title.
_FIRM = re.compile(
    r"\b(COMMITTEE|COMMITEE|COMM|CMTE|CTE|COUNCIL|MASSACHUSETTS|PARTY|PAC|CAMPAIGN|DESIGNS?"
    r"|PRINTING|PRINT|MEDIA|CONSULTING|STRATEG\w*|GROUP|ASSOC\w*|COMPANY|CO|BROS|SONS|CLUB|CENTER"
    r"|FOUNDATION|SCHOOL|CHURCH|RESTAURANT|CAFE|BAR|GRILL|PUB|TAVERN|PIZZA|BAKERY|MARKET|STORE"
    r"|SHOP|HOTEL|INN|CATERING|PHOTO\w*|STUDIOS?|FLORIST|FLOWERS|SERVICES?|SOLUTIONS|MARKETING"
    r"|COMMUNICATIONS|RESEARCH|LAW|BANK|TRUST|UNION|DONUTS|PLACE|HOUSE|ROOM|HALL|PARK|DEPOT|TOURS?"
    r"|FARMS?|GOLF|FUND|HIGH|TIMES|NEWS|GLOBE|COPY|PRESS|SIGNS?|GRAPHICS|CREATIVE|LLC|INC|&|AND"
    r"|THE|OF|FOR)\b"
)
_TITLE = re.compile(r"\b(MR|MRS|MS|MISS|DR|JR|SR|II|III|IV|ESQ)\b\.?")


def person_name(name: str | None) -> dict[str, str] | None:
    """The first and last words of a name that could be a person's, the given name first; None for
    one with a firm's word or a digit, or of fewer than two words or more than four. The silver SQL
    looks both up among the names of OCPF's individual givers."""
    text = _TITLE.sub("", (name or "").upper())
    if _FIRM.search(text) or re.search(r"\d", text):
        return None
    if "," in text:
        last, *rest = text.split(",")
        text = " ".join([*rest, last])
    words = re.sub(r"[^A-Z' \-]", " ", text).split()
    if not 2 <= len(words) <= 4:
        return None
    return {"first": words[0], "last": words[-1]}


def _category_struct(
    record_type: str | None, clarified: str | None, description: str | None, payee: str | None
) -> dict[str, str]:
    placed, source = category(record_type, clarified, description, payee)
    return {"category": placed, "source": source}


def register(con: duckdb.DuckDBPyConnection) -> None:
    """Make the rules DuckDB functions on `con`, each of which sees a NULL as None:
    `ma_spending_category(record_type, clarified, description, payee)`, a struct of the `category`
    and its `source`; `ma_own_money(clarified, description)`; `ma_independent(clarified,
    description, category, reported)`; `ma_spender_key(name)`; `ma_strip_bank_wording(name)`;
    `ma_payee_key(stripped)`; and `ma_person_name(stripped)`, a struct of the `first` and `last`."""
    text = "VARCHAR"
    udfs = (
        ("ma_spending_category", _category_struct, [text] * 4, CATEGORY_TYPE),
        ("ma_own_money", own_money, [text] * 2, "BOOLEAN"),
        ("ma_independent", independent, [*[text] * 3, "BOOLEAN"], "BOOLEAN"),
        ("ma_spender_key", spender_key, [text], text),
        ("ma_strip_bank_wording", strip_bank_wording, [text], text),
        ("ma_payee_key", payee_key, [text], text),
        ("ma_person_name", person_name, [text], "STRUCT(first VARCHAR, last VARCHAR)"),
    )
    for name, function, parameters, returns in udfs:
        # DuckDB's stub leaves one overload's return type unknown.
        con.create_function(  # pyright: ignore[reportUnknownMemberType]
            name, function, [*parameters], returns, null_handling=FunctionNullHandling.SPECIAL
        )
