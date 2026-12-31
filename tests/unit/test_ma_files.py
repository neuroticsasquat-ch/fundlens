"""How OCPF's files are read and what shape an API response must have (state foundation spec §4,
NEU-3124)."""

import json
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fundlens.states.ma.catalogue import (
    ApiFile,
    BadResponse,
    CommitteeYear,
    ballot_measures,
    files,
    read_tsv,
)
from tests.fake_ocpf import FIXTURES, fixture

TODAY_FILES = files(2024, 2026)
RESPONSES = {file.name: file for file in TODAY_FILES if isinstance(file, ApiFile)}


def test_a_newline_inside_a_quoted_field_is_part_of_one_row() -> None:
    query = f"SELECT Item_ID, Description FROM {read_tsv(FIXTURES / 'report-items.txt')}"

    with duckdb.connect() as con:
        rows = dict(con.execute(query).fetchall())

    assert len(rows) == 26
    assert rows["700002"] == "Fundraiser at the hall,\r\nsecond night"


def test_a_file_with_a_header_and_no_rows_reads_as_empty(tmp_path: Path) -> None:
    header = (FIXTURES / "report-items.txt").read_bytes().partition(b"\r\n")[0]
    (tmp_path / "empty.txt").write_bytes(header + b"\r\n")

    with duckdb.connect() as con:
        relation = con.sql(f"SELECT * FROM {read_tsv(tmp_path / 'empty.txt')}")

        assert relation.columns[0] == "Item_ID"
        assert relation.fetchall() == []


@pytest.mark.parametrize(
    ("file", "name"),
    [
        ("ballot_measures_2024", "ballot_measures.json"),
        ("ballot_flags_statewide_2024", "ballot_flags.json"),
        ("ballot_flags_county_2023", "ballot_flags.json"),
        ("ballot_flags_mayoral_2024", "mayoral.json"),
        ("ballot_flags_council_2023", "ballot_flags.json"),
        ("special_elections_2024", "special_elections.json"),
        ("districts", "districts.json"),
    ],
)
def test_each_responses_fixture_has_its_shape(file: str, name: str) -> None:
    value = json.loads(fixture(name))

    assert RESPONSES[file].records(value) >= 1


# Each with the response as the server would send it.
OTHER_SHAPES = [
    ("ballot_measures_2024", '{"reports": []}'),
    ("ballot_measures_2024", '[{"id": 1}]'),
    (
        "ballot_measures_2024",
        '[{"id": 1, "ballotYear": 2024, "description": "",'
        ' "supportingCommittees": [{}], "opposingCommittees": []}]',
    ),
    (
        "ballot_measures_2024",
        '[{"id": 1, "ballotYear": 2024, "description": "An Example Measure",'
        ' "supportingCommittees": [], "opposingCommittees": []}]',
    ),
    (
        "ballot_measures_2024",
        '[{"id": 1, "ballotYear": 2024, "description": "Question 1: An Example Measure",'
        ' "supportingCommittees": [{"cpfId": 1, "reports": [{"reportYear": 2024,'
        ' "receiptsYtdNumeric": 5, "currentCashOnHand": "n/a"}]}], "opposingCommittees": []}]',
    ),
    ("ballot_flags_statewide_2024", "[]"),
    ("ballot_flags_mayoral_2024", '{"reports": []}'),
    ("special_elections_2024", "[null]"),
    (
        "special_elections_2024",
        '[{"id": 1, "generalElectionYear": 2024, "office": "House", "districtCode": 349,'
        ' "primaryElectionDate": "", "generalElectionDate": "", "candidates": [{}]}]',
    ),
    # There are always districts: an empty list is a broken answer, not a quiet year.
    ("districts", "[]"),
]


@pytest.mark.parametrize(("file", "body"), OTHER_SHAPES)
def test_a_response_of_another_shape_is_refused(file: str, body: str) -> None:
    with pytest.raises(BadResponse):
        RESPONSES[file].records(json.loads(body))


@pytest.mark.parametrize(
    "file",
    [name for name in RESPONSES if name != "districts"],
)
def test_a_quiet_year_has_no_records_and_is_no_error(file: str) -> None:
    wrapped = file.startswith("ballot_flags") and "mayoral" not in file

    assert RESPONSES[file].records({"reports": []} if wrapped else []) == 0


@pytest.mark.parametrize("cash", ["-$1,234.50", "($1,234.50)", "$-1,234.50"])
def test_a_measures_number_sides_and_totals_are_read(cash: str) -> None:
    body = fixture("ballot_measures.json").decode().replace("$103.00", cash)

    first, _ = ballot_measures(json.loads(body))

    assert (first.year, first.number, first.title) == (2024, 1, "An Example Measure")
    yes, no = first.committees
    assert (yes.cpf_id, yes.side, no.cpf_id, no.side) == ("90400", "support", "90401", "oppose")
    assert yes.years[1] == CommitteeYear(2024, Decimal(403), Decimal("-1234.50"))


def test_a_year_not_begun_has_no_year_file() -> None:
    names = {file.name for file in files(2028, 2027)}

    assert "reports_2027" in names
    assert "reports_2028" not in names
    # The API answers for a year with nothing in it yet, but refuses its ballot flags.
    assert "special_elections_2028" in names
    assert "ballot_measures_2028" in names
    flags = {name for name in names if name.startswith("ballot_flags")}
    assert len(flags) == 4
    assert all(name.endswith("_2027") for name in flags)
