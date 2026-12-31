"""OCPF's files (state foundation spec §4): where each is, what shape it must have to be kept,
and how its tab-delimited members are read.

A bulk file is a zip of tab-delimited members. An API response is JSON from the website's own,
undocumented API, so each endpoint's shape is checked: a list of records, bare or under
`reports`, each with the fields the pipeline reads it by.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal, cast

# The first cycle built: 2024 and 2026 come before the backfill of 2002–2022 (spec §10), which
# measures the older files first.
FIRST_CYCLE = 2024

# The columns each member of a bulk zip must have, as measured on 2026-12-25. One added is no
# error; one missing or renamed fails the step.
_REPORTS = tuple(
    (
        "Report_ID GUID CPF_ID Filer_CPF_ID Report_Type_ID Report_Type_Description Is_Amendment "
        "Amendment_To_Report_ID Filing_Date Reporting_Period Report_Year Start_Date End_Date "
        "Start_Balance Receipts_Total Subtotal Expenditures_Total End_Balance Inkinds_Total "
        "Receipts_Unitemized_Total Receipts_Itemized_Total Expenditures_Unitemized_Total "
        "Expenditures_Itemized_Total Inkinds_Unitemized_Total Inkinds_Itemized_Total "
        "Liabilities_Itemized_Total Savings_Total Out_Of_Pocket_Itemized_Total "
        "Out_Of_Pocket_Unitemized_Total Deposit_Sequence Reimbursee Payments_Made Interest "
        "Account_Name Check_Number OCPF_Candidate_First_Name OCPF_Candidate_Last_Name "
        "OCPF_Full_Name OCPF_Depository_Bank_Name OCPF_District_Code OCPF_Office OCPF_District "
        "OCPF_Comm_Name Payment_Date In_Transit_Adjustment Vendor_Name"
    ).split()
)
_REPORT_ITEMS = tuple(
    (
        "Item_ID Report_ID Record_Type_ID Date Amount Name First_Name Street_Address City State "
        "Zip Description Related_CPF_ID Occupation Employer Principal_Officer Tender_Type_ID "
        "Clarified_Name Clarified_Purpose Is_Supported Is_Previous_Year_Receipt"
    ).split()
)
_ALL_FILERS = (
    "CPF ID",
    "Account Type Code",
    "Comm_Name",
    "Is_Candidate_Only",
    "Candidate First Name",
    "Candidate Last Name",
    "Candidate Street Address",
    "Candidate City",
    "Candidate State",
    "Candidate Zip Code",
    "Treasurer First Name",
    "Treasurer Last Name",
    "Comm Street Address",
    "Comm City",
    "Comm State",
    "Comm Zip Code",
    "Chair First Name",
    "Chair Last Name",
    "Organization Date",
    "District Code Sought",
    "Office Type Sought",
    "District Name Sought",
    "District Code Held",
    "Office Type Held",
    "District Name Held",
    "Related Candidate CPF ID",
    "Closed Date",
    "Party Affiliation",
)
_CANDIDATES = tuple(c for c in _ALL_FILERS if c != "Related Candidate CPF ID")
_PACS = (
    "CPF ID",
    "Account Type Code",
    "Comm_Name",
    "Treasurer First Name",
    "Treasurer Last Name",
    "Comm Street Address",
    "Comm City",
    "Comm State",
    "Comm Zip Code",
    "Chair First Name",
    "Chair Last Name",
    "Organization Date",
    "Closed Date",
)
_LPCS = (*_PACS[:-1], "Party Affiliation")
_MISC_REPORTS = tuple(
    (
        "Misc_Report_ID Report_Type Date Start_Date Filing_Date Filing_Entity Filer_CPF_ID "
        "Filer_Type Filer_First_Name Filer_Last_Name Filer_Street_Address Filer_City Filer_State "
        "Filer_Zip_Code Signatory_Name Signatory_First_Name Signatory_Last_Name Signatory_Title "
        "Position Expenditure_Total Receipt_Total Liability_Total BQ_Type State_BQ_Number "
        "State_BQ_Description Local_BQ_City Local_BQ_Election_Date Local_BQ_Number "
        "Local_BQ_Description Candidates"
    ).split()
)
_MISC_ITEMS = tuple(
    (
        "Item_ID Report_ID Record_Type_ID Date Amount Name First_Name Street_Address City State "
        "Zip_Code Description Related_CPF_ID Affected_Candidate_Name Is_Supported"
    ).split()
)


@dataclass(frozen=True)
class BulkZip:
    """One zip of the bulk store."""

    # Its bronze file's name.
    name: str
    # Below `OCPF_BULK_URL`.
    path: str
    # Each member it must hold, with the columns that member must have.
    members: Mapping[str, tuple[str, ...]]


class BadResponse(Exception):
    """An API response that is not the shape of its endpoint's."""


@dataclass(frozen=True)
class ApiFile:
    """One response of the API."""

    # Its bronze file's name.
    name: str
    # Below `OCPF_API_URL`.
    path: str
    # How many records a parsed response holds; raises `BadResponse` when it is not this
    # endpoint's shape.
    records: Callable[[object], int]


def _records(value: object, fields: frozenset[str]) -> list[dict[str, object]]:
    """`value` as a list of objects, each with `fields`."""
    if not isinstance(value, list):
        raise BadResponse("no list of records")
    found = cast(list[object], value)
    for number, record in enumerate(found):
        if not isinstance(record, dict):
            raise BadResponse(f"record {number} is not an object")
        if missing := fields - cast(dict[str, object], record).keys():
            raise BadResponse(f"record {number} lacks {', '.join(sorted(missing))}")
    return cast(list[dict[str, object]], found)


_FLAG_FIELDS = frozenset({"cpfId", "officeSought", "districtCodeSought"})


# `Question 1: State Auditor's Authority to Audit the Legislature`: OCPF gives a question's number
# nowhere else.
_QUESTION = re.compile(r"Question (\d+): (.+)", re.DOTALL)
_SIDES: dict[str, Literal["support", "oppose"]] = {
    "supportingCommittees": "support",
    "opposingCommittees": "oppose",
}


@dataclass(frozen=True)
class CommitteeYear:
    """What OCPF gives as one committee's totals for one year, over the reports it has filed."""

    year: int
    receipts: Decimal
    # At the end of the last of those reports.
    cash_on_hand: Decimal


@dataclass(frozen=True)
class MeasureCommittee:
    """A committee on one side of a ballot measure."""

    cpf_id: str
    side: Literal["support", "oppose"]
    years: tuple[CommitteeYear, ...]


@dataclass(frozen=True)
class BallotMeasure:
    """One ballot measure of a year, as `ballot_measures` lists it."""

    year: int
    number: int
    title: str
    committees: tuple[MeasureCommittee, ...]


def _dollars(value: object) -> Decimal:
    """`$3,905.73`, or a number, as money; below zero with a minus sign or in brackets."""
    text = re.sub(r"[$,]", "", str(value))
    if text.startswith("(") and text.endswith(")"):
        text = f"-{text[1:-1]}"
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise BadResponse(f"{value!r} is no amount") from exc


def _whole(value: object) -> int:
    try:
        return int(str(value))
    except ValueError as exc:
        raise BadResponse(f"{value!r} is no whole number") from exc


def ballot_measures(value: object) -> list[BallotMeasure]:
    """The measures of a `ballot_measures` response. Raises `BadResponse` when it is not of the
    endpoint's shape, or a description gives no question number."""
    totals = frozenset({"reportYear", "receiptsYtdNumeric", "currentCashOnHand"})
    found: list[BallotMeasure] = []
    for measure in _records(value, frozenset({"ballotYear", "description", *_SIDES})):
        description = str(measure["description"]).strip()
        question = _QUESTION.fullmatch(description)
        if question is None:
            raise BadResponse(f"{description!r} gives no question number")
        committees = tuple(
            MeasureCommittee(
                str(committee["cpfId"]),
                side,
                tuple(
                    CommitteeYear(
                        _whole(year["reportYear"]),
                        _dollars(year["receiptsYtdNumeric"]),
                        _dollars(year["currentCashOnHand"]),
                    )
                    for year in _records(committee["reports"], totals)
                ),
            )
            for listed, side in _SIDES.items()
            for committee in _records(measure[listed], frozenset({"cpfId", "reports"}))
        )
        found.append(
            BallotMeasure(_whole(measure["ballotYear"]), int(question[1]), question[2], committees)
        )
    return found


def _measures(value: object) -> int:
    return len(ballot_measures(value))


def _listed_flags(value: object) -> int:
    return len(_records(value, _FLAG_FIELDS))


def _wrapped_flags(value: object) -> int:
    if not isinstance(value, dict):
        raise BadResponse("not an object holding `reports`")
    return _listed_flags(cast(dict[str, object], value).get("reports"))


def _special_elections(value: object) -> int:
    fields = ("id", "generalElectionYear", "office", "districtCode", "candidates")
    dates = ("primaryElectionDate", "generalElectionDate")
    specials = _records(value, frozenset({*fields, *dates}))
    for special in specials:
        _records(special["candidates"], frozenset({"cpfId"}))
    return len(specials)


def _districts(value: object) -> int:
    districts = _records(value, frozenset({"code", "office", "description"}))
    if not districts:
        # Not a quiet year: there are always districts.
        raise BadResponse("no districts")
    return len(districts)


# The responses asked for each year, by the name of their bronze file less the year. The ballot
# flags are the filers on the ballot, by the office group they are listed under.
_YEARLY: tuple[tuple[str, str, Callable[[object], int]], ...] = (
    ("ballot_measures", "reports/ballotQuestions/byQuestion/{year}", _measures),
    ("ballot_flags_statewide", "reports/statewide/ytd/{year}?onBallot=true", _wrapped_flags),
    ("ballot_flags_county", "reports/county/ytd/{year}?onBallot=true", _wrapped_flags),
    ("ballot_flags_mayoral", "reports/mayoral/depository/{year}?onBallot=true", _listed_flags),
    ("ballot_flags_council", "reports/cc/ytd/{year}?onBallot=true", _wrapped_flags),
    ("special_elections", "reports/specialelections/{year}", _special_elections),
)
# Refused with a 400 for a year not begun, where the others answer with an empty list (2026-12-28).
_BEGUN_ONLY = "ballot_flags_"


def files(cycle: int, this_year: int) -> list[BulkZip | ApiFile]:
    """Every file of `cycle`'s bronze as of `this_year`, the bulk zips first.

    Its two years' files of reports, but none for a year not begun, which OCPF has not published;
    the filers and outside spending as they stand; and each API response of both years, but no
    ballot flags for a year not begun, which the API refuses.
    """
    years = (cycle - 1, cycle)
    year_members = {"reports.txt": _REPORTS, "report-items.txt": _REPORT_ITEMS}
    reports = [
        BulkZip(f"reports_{year}", f"ocpf-{year}-reports.zip", year_members)
        for year in years
        if year <= this_year
    ]
    filers = {
        "all_filers.txt": _ALL_FILERS,
        "candidates.txt": _CANDIDATES,
        "pacs.txt": _PACS,
        "lpcs.txt": _LPCS,
    }
    spending = {"misc-reports.txt": _MISC_REPORTS, "misc-report-items.txt": _MISC_ITEMS}
    responses = [
        ApiFile(f"{name}_{year}", path.format(year=year), records)
        for name, path, records in _YEARLY
        for year in years
        if year <= this_year or not name.startswith(_BEGUN_ONLY)
    ]
    return [
        *reports,
        BulkZip("filers", "ocpf-filers.zip", filers),
        BulkZip("outside_spending", "independent-spending-report-data.zip", spending),
        *responses,
        ApiFile("districts", "districts", _districts),
    ]


def check_cycle(cycle: int, today: date) -> str | None:
    """Why `cycle` is not one to extract on `today`, or None."""
    if cycle % 2:
        return f"cycle {cycle} is not an even year"
    if cycle < FIRST_CYCLE:
        return f"Massachusetts is built from {FIRST_CYCLE}"
    if cycle - 1 > today.year:
        return f"cycle {cycle} has not begun"
    return None


def read_tsv(path: Path) -> str:
    """The DuckDB table function that reads one member of a bulk zip, every column text.

    Serially: a quoted field may hold a newline, which DuckDB's parallel reader fails on (spec
    §4). Each line ends in a tab, so the last column is empty and unnamed.
    """
    quoted = str(path).replace("'", "''")
    return (
        f"read_csv('{quoted}', delim = '\\t', quote = '\"', escape = '\"', header = true,"
        " all_varchar = true, parallel = false)"
    )
