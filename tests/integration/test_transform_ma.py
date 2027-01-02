"""`fundlens transform --jurisdiction MA` over the invented OCPF files of `tests/fixtures/ocpf/`, in
MinIO (state foundation spec §3.2, §6; NEU-3125), and `fundlens seats --jurisdiction MA` over the
same (NEU-3126). The receipts of each kind, counted once, are NEU-3127's, and the reported totals
NEU-3128's, the ballot measures NEU-3139's, and the payments NEU-3143's."""

import hashlib
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import psycopg
import pytest
from typer.testing import CliRunner

from fundlens import cli, markers, paths, states
from fundlens.paths import SilverTable
from fundlens.r2 import R2
from fundlens.settings import get_settings
from fundlens.states.ma import seats
from fundlens.states.ma.catalogue import BadResponse
from fundlens.transform import state as state_transform
from fundlens.transform.runner import ChecksFailed, Limits
from tests.fake_ocpf import FILER_MEMBERS, SPENDING_MEMBERS, fixture, zip_of
from tests.integration.conftest import REPO_ROOT, bucket_name, empty_store, point_cli_at

BUILD = "20261225T030000Z"
CYCLE = 2024

type Rows = dict[str, dict[str, object]]


# What each API response the transform reads holds: one mayor on 2023's ballot, and one special
# election in 2024. `put_bronze` adds 2024's ballot measures, which tests edit.
RESPONSES = {
    f"ballot_flags_{office}_{year}": b'{"reports": []}'
    for office in ("statewide", "county", "council")
    for year in (2023, 2024)
} | {
    "ballot_flags_mayoral_2023": fixture("mayoral.json"),
    "ballot_flags_mayoral_2024": b"[]",
    "ballot_measures_2023": b"[]",
    "special_elections_2023": b"[]",
    "special_elections_2024": fixture("special_elections.json"),
}


def put_bronze(store: R2, *, edits: dict[str, tuple[bytes, bytes]] | None = None) -> None:
    """The cycle's year files, filers, outside spending and API responses, as extract writes them.
    A year file holds its own year's reports, and every item is of one of 2024's. `edits` replaces
    bytes that must be there in the member or response it names."""

    def body(name: str) -> bytes:
        found = fixture(name)
        if name in (edits or {}):
            old, new = (edits or {})[name]
            assert old in found
            found = found.replace(old, new)
        return found

    header, *reports = body("reports.txt").splitlines(keepends=True)
    year = header.split(b"\t").index(b"Report_Year")
    items = body("report-items.txt")
    zips = {
        "filers": {name: body(name) for name in FILER_MEMBERS},
        "outside_spending": {name: body(name) for name in SPENDING_MEMBERS},
    }
    for file, its_year, its_items in (
        ("reports_2023", b"2023", items.splitlines(keepends=True)[0]),
        ("reports_2024", b"2024", items),
    ):
        own = [report for report in reports if report.split(b"\t")[year] == its_year]
        zips[file] = {"reports.txt": b"".join([header, *own]), "report-items.txt": its_items}
    for file, members in zips.items():
        store.put(f"{paths.bronze_dir(CYCLE, file, 'MA')}2026-12-25.zip", zip_of(members))
    responses = {**RESPONSES, "ballot_measures_2024": body("ballot_measures.json")}
    for file, response in responses.items():
        store.put(f"{paths.bronze_dir(CYCLE, file, 'MA')}2026-12-25.json", response)


def transform(store: R2, data_dir: Path) -> None:
    state_transform.transform(
        states.STATES["MA"],
        CYCLE,
        store,
        build_id=BUILD,
        data_dir=data_dir,
        sql_dir=REPO_ROOT / "sql",
        docs_dir=REPO_ROOT / "docs" / "dataset",
        limits=Limits("1GB", "1GB", 2),
    )


@pytest.fixture(scope="module")
def silver(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[SilverTable, Rows]]:
    """The fixture's silver tables, transformed once: each row by its committee's or candidate's
    id, a receipt or payment by its OCPF item's, a ballot measure by its own. Read only."""
    store = empty_store(bucket_name("transform-ma"))
    work = tmp_path_factory.mktemp("transform-ma")
    put_bronze(store)
    transform(store, work / "data")
    marker = markers.read("transformed", store, cycle=CYCLE, build_id=BUILD, jurisdiction="MA")
    assert marker is not None
    tables: dict[SilverTable, Rows] = {}
    keys: dict[SilverTable, str] = {
        "committee": "committee_id",
        "candidate": "candidate_id",
        "candidate_committee_link": "committee_id",
        "contribution": "source_record_id",
        "committee_transfer": "source_record_id",
        "contributor": "contributor_key",
        "organization_receipt": "source_record_id",
        "reported_total": "committee_id",
        "ballot_measure": "measure_id",
        "ballot_measure_committee": "measure_id, committee_id",
        "ballot_measure_spending": "source_record_id",
        "operating_expenditure": "source_record_id",
    }
    assert marker.row_counts.keys() == keys.keys()
    with duckdb.connect() as con:
        for table, key in keys.items():
            part = f"{paths.silver_partition(table, CYCLE, BUILD, 'MA')}/{paths.part(0)}"
            local = store.download_to(part, work / f"{table}.parquet")
            found = con.execute(
                "SELECT * FROM read_parquet(?, hive_partitioning = false)", [str(local)]
            )
            names = [column[0] for column in found.description or []]
            rows = [dict(zip(names, row, strict=True)) for row in found.fetchall()]
            tables[table] = {
                " ".join(str(row[column]) for column in key.split(", ")): row for row in rows
            }
            assert len(rows) == len(tables[table]) == marker.row_counts[table]
    yield tables
    store.delete_prefix("")


def test_every_filer_with_a_report_is_a_committee_of_its_kind(
    silver: dict[SilverTable, Rows],
) -> None:
    # 90200, a party committee that filed nothing in the cycle, is not one of its committees, nor
    # is 99999, the bank that filed reports for others.
    assert {key: (row["type"], row["designation"]) for key, row in silver["committee"].items()} == {
        "MA-90001": ("H", "P"),
        "MA-90002": ("CAND", "P"),
        "MA-90003": ("S", "P"),
        "MA-90004": ("CAND", "P"),
        "MA-90005": ("CAND", "P"),
        "MA-90006": ("CAND", "P"),
        "MA-90100": ("N", None),
        "MA-90300": ("SF", None),
        "MA-90301": ("SF", None),
        "MA-90400": ("BM", None),
        "MA-90401": ("BM", None),
    }


def test_a_candidate_and_their_committee_share_one_id(silver: dict[SilverTable, Rows]) -> None:
    assert silver["candidate"].keys() == {
        "MA-90001",
        "MA-90002",
        "MA-90003",
        "MA-90004",
        "MA-90005",
        "MA-90006",
    }
    for key, candidate in silver["candidate"].items():
        assert candidate["principal_committee_id"] == key
        assert silver["committee"][key]["candidate_id"] == key
        link = silver["candidate_committee_link"][key]
        assert (link["candidate_id"], link["designation"]) == (key, "P")


def test_a_filer_who_changed_district_mid_cycle_has_the_later_one(
    silver: dict[SilverTable, Rows],
) -> None:
    """90003 sought a House seat in 2023 and a Senate seat at the end of 2024. The filers file, and
    a 2024 report amended in 2026, name the statewide office they seek today."""
    candidate = silver["candidate"]["MA-90003"]

    assert (candidate["office"], candidate["district"]) == ("S", "105")
    assert silver["committee"]["MA-90003"]["name"] == "Sample Senate Committee"


def test_a_candidate_with_no_committee_gives_it_their_own_name(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90004"]["name"] == "Alex Specimen, Jr."
    candidate = silver["candidate"]["MA-90004"]
    assert candidate["name"] == "Specimen, Alex Jr."
    assert (candidate["office"], candidate["district"]) == ("city_council", "5035")


def test_a_party_is_its_fec_code_and_one_the_fec_has_no_code_for_is_other(
    silver: dict[SilverTable, Rows],
) -> None:
    # 90100 is a PAC the filers file calls Democratic.
    assert {key: row["party"] for key, row in silver["committee"].items()} == {
        "MA-90001": "DEM",
        "MA-90002": None,
        "MA-90003": "GR",
        "MA-90004": "OTH",
        "MA-90005": None,
        "MA-90006": None,
        "MA-90100": None,
        "MA-90300": None,
        "MA-90301": None,
        "MA-90400": None,
        "MA-90401": None,
    }


def test_a_segregated_fund_names_its_candidate_and_is_not_their_campaign(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90300"]["candidate_id"] == "MA-90003"
    assert silver["candidate_committee_link"]["MA-90300"]["designation"] == "U"


def test_a_segregated_fund_of_a_party_committee_names_no_candidate(
    silver: dict[SilverTable, Rows],
) -> None:
    assert silver["committee"]["MA-90301"]["candidate_id"] is None
    assert "MA-90301" not in silver["candidate_committee_link"]


def test_each_item_is_counted_once_in_the_table_of_its_kind(
    silver: dict[SilverTable, Rows],
) -> None:
    """In no table: 700010, a late contribution report's repeat of 700001; 700011, a lump of many
    members' gifts; 700018, a reimbursement's sub-item; 700020, a payment on a
    bank report; 700024, interest; and the payments."""
    assert {
        table: {key: row["amount"] for key, row in silver[table].items()}
        for table in ("contribution", "committee_transfer", "organization_receipt")
    } == {
        "contribution": {
            "700001": Decimal(100),
            "700002": Decimal(50),
            "700007": Decimal(500),
            "700008": Decimal(1000),
            "700009": Decimal(80),
            "700012": Decimal(-25),
            "700016": Decimal(30),
        },
        "committee_transfer": {
            "700003": Decimal(200),
            "700013": Decimal(50),
            "700021": Decimal(70),
            "700022": Decimal(-40),
        },
        "organization_receipt": {
            "700004": Decimal(25),
            "700014": Decimal(60),
            "700015": Decimal(15),
            "700017": Decimal(45),
            "700019": Decimal(10),
            "700023": Decimal(400),
            "700025": Decimal(50),
            "700026": Decimal(150),
        },
    }


def test_a_gift_has_its_giver_as_filed_and_the_federal_contributor_key(
    silver: dict[SilverTable, Rows],
) -> None:
    gift = silver["contribution"]["700001"]

    assert gift["contributor_name"] == "Sample, Sam"
    assert gift["contributor_key"] == "SAMPLE, SAM|02199|EXAMPLE SCHOOL|TEACHER"
    assert (gift["recipient_committee_id"], gift["candidate_id"]) == ("MA-90001", "MA-90001")
    assert (gift["date"], gift["transaction_type"]) == (date(2024, 1, 15), "201")
    assert (gift["report_type"], gift["file_num"], gift["donor_id"]) == ("60", 800001, None)
    # A PAC raises for no candidate, and a suffix is out of the key.
    in_kind = silver["contribution"]["700016"]
    assert (in_kind["recipient_committee_id"], in_kind["candidate_id"]) == ("MA-90100", None)
    assert in_kind["contributor_name"] == "Specimen, Alex Jr."
    assert in_kind["contributor_key"] == "SPECIMEN, ALEX|02199||"


def test_a_candidates_own_money_is_self_funding(silver: dict[SilverTable, Rows]) -> None:
    """A gift in their own name, whatever its case and middle initial, a loan, and what they paid a
    shop for the campaign, whose giver is the candidate and not the shop."""
    rows = silver["contribution"]

    assert {key for key, row in rows.items() if row["is_self_funding"]} == {
        "700007",
        "700008",
        "700009",
    }
    out_of_pocket = rows["700009"]
    assert out_of_pocket["contributor_name"] == "Specimen, Alex Jr."
    assert out_of_pocket["contributor_city"] is None
    assert out_of_pocket["memo_text"] == "Example Print Shop: Yard signs"


def test_a_committee_gift_with_no_id_is_the_one_committees_it_names_or_an_organizations(
    silver: dict[SilverTable, Rows],
) -> None:
    """No committee has 700014's name, two have 700019's, and 700015's is the recipient's own.
    700021's id is the recipient's own, and 700022 is a refund that gives no first name."""
    assert {
        key: (row["from_committee_id"], row["to_committee_id"], row["candidate_id"], row["side"])
        for key, row in silver["committee_transfer"].items()
    } == {
        "700003": ("MA-90100", "MA-90001", "MA-90001", "receipt"),
        "700013": ("MA-90003", "MA-90001", "MA-90001", "receipt"),
        "700021": ("MA-90100", "MA-90001", "MA-90001", "receipt"),
        "700022": ("MA-90100", "MA-90001", "MA-90001", "receipt"),
    }
    assert {
        key: row["organization_key"] for key, row in silver["organization_receipt"].items()
    } == {
        "700004": "EXAMPLE WIDGETS",
        "700014": "EXAMPLETON FIREFIGHTERS PAC",
        "700015": "FRIENDS OF PAT EXAMPLE",
        "700017": "EXAMPLE WORKERS UNION",
        "700019": "PLACEHOLDER FOR MAYOR",
        "700023": "EXAMPLE WIDGETS",
        "700025": "EXAMPLE WIDGETS",
        "700026": "EXAMPLE WORKERS UNION",
    }


def test_a_contributor_is_each_key_of_a_contribution_with_its_net_amount(
    silver: dict[SilverTable, Rows],
) -> None:
    """The refund names no employer, so it is a key of its own until resolution."""
    assert {
        key: (row["contribution_count"], row["amount_total"])
        for key, row in silver["contributor"].items()
    } == {
        "SAMPLE, SAM|02199|EXAMPLE SCHOOL|TEACHER": (1, Decimal(100)),
        "SAMPLE, SAM|02199||": (1, Decimal(-25)),
        "SPECIMEN, ALEX|02199||": (2, Decimal(80)),
        "SPECIMEN, ALEX|||": (1, Decimal(80)),
        "EXAMPLE, PAT Q|02199||": (1, Decimal(500)),
        "EXAMPLE, PAT|02199||": (1, Decimal(1000)),
    }


def test_a_committees_reported_total_is_its_own_reports(silver: dict[SilverTable, Rows]) -> None:
    """90001's year-end report, whose opening balance repeats its closing one; 90003's bank report
    of 2023, which no year-end report closed, and its year-end report of 2024, whose December bank
    report is not added; and the periodic report of 90100, a PAC, with a lump of small gifts."""

    def figures(committee: str) -> dict[str, object]:
        row = silver["reported_total"][committee]
        return {
            name: value
            for name, value in row.items()
            if value is not None and name not in ("cycle", "source", "jurisdiction", "committee_id")
        }

    assert figures("MA-90001") == {
        "source_file": "year_end",
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 1, 31),
        "receipts": Decimal(2015),
        "disbursements": Decimal(880),
        "cash_on_hand_start": Decimal(50),
        "cash_on_hand_end": Decimal(1185),
        "debts_owed_by": Decimal(1000),
        "individual_unitemized": Decimal(0),
        "candidate_loans": Decimal(1000),
    }
    assert figures("MA-90003") == {
        "source_file": "year_end+bank",
        "period_start": date(2023, 6, 1),
        "period_end": date(2024, 12, 31),
        "receipts": Decimal(100),
        "disbursements": Decimal(30),
        "cash_on_hand_start": Decimal(5),
        "cash_on_hand_end": Decimal(75),
        "debts_owed_by": Decimal(0),
        "individual_unitemized": Decimal(100),
        "candidate_loans": Decimal(0),
    }
    assert figures("MA-90100") == {
        "source_file": "periodic",
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 1, 31),
        "receipts": Decimal(300),
        "disbursements": Decimal(40),
        "cash_on_hand_start": Decimal(10),
        "cash_on_hand_end": Decimal(270),
        "debts_owed_by": Decimal(0),
        "individual_unitemized": Decimal(300),
        "candidate_loans": Decimal(0),
    }


def test_each_payment_is_read_once_with_its_payee_and_category(
    silver: dict[SilverTable, Rows],
) -> None:
    """Of the bank's payments 700029, moved into savings, is not counted, nor are 700030, worded as
    an independent expenditure, and 700031, whose amount the committee reported as one. 700027 has
    no name and 700028 only the bank's words. 700032's payee is a giver's name. 700036 to 700038 are
    a ballot question committee's.

    Left out: 700034 and 700035, the charges of the card bill 700033; 700006, an independent
    expenditure PAC's 315; 700040, an initial report's repeat of 700039, where 700041 is the
    initial report's alone; and 700042, a loan repaid on an account's own year-end report."""
    print_shop, mail_house, bank = (
        "EXAMPLE PRINT SHOP",
        "EXAMPLE MAIL HOUSE",
        "EXAMPLETON SAVINGS BANK",
    )
    assert {
        key: tuple(
            row[name]
            for name in (
                "committee_id",
                "amount",
                "counted",
                "payee_key",
                "payee_is_person",
                "spending_category",
                "category_source",
            )
        )
        for key, row in silver["operating_expenditure"].items()
    } == {
        "700005": ("MA-90001", 75, True, print_shop, False, "mail", "purpose_rule"),
        "700027": ("MA-90001", 20, True, None, False, "other", "unclassified"),
        "700028": ("MA-90001", 40, True, None, False, "other", "unclassified"),
        "700029": ("MA-90001", 500, False, bank, False, "transfers_fees", "purpose_rule"),
        "700030": ("MA-90001", 60, False, mail_house, False, "media", "purpose_rule"),
        "700031": ("MA-90001", 150, False, mail_house, False, "mail", "purpose_rule"),
        "700032": ("MA-90001", 35, True, "SAM SAMPLE", True, "payroll", "purpose_rule"),
        "700033": ("MA-90003", 30, True, bank, False, "credit_card", "purpose_rule"),
        "700036": ("MA-90400", 230, True, print_shop, False, "field", "purpose_rule"),
        "700037": (
            "MA-90400",
            60,
            True,
            "FRIENDS OF PAT EXAMPLE",
            False,
            "transfers_fees",
            "purpose_rule",
        ),
        "700038": (
            "MA-90400",
            10,
            True,
            "EXAMPLE CARD PROCESSOR",
            False,
            "transfers_fees",
            "purpose_rule",
        ),
        "700039": ("MA-90002", 45, True, print_shop, False, "mail", "purpose_rule"),
        "700041": ("MA-90002", 12, True, "SAM SAMPLE", True, "transfers_fees", "purpose_rule"),
    }


def test_a_payments_clarified_name_and_purpose_stand_for_the_banks(
    silver: dict[SilverTable, Rows],
) -> None:
    rows = silver["operating_expenditure"]
    clarified = rows["700029"]

    assert (clarified["payee_name"], clarified["purpose"], clarified["memo_text"]) == (
        "Exampleton Savings Bank",
        "Transfer to savings",
        "Transfer",
    )
    # With nothing clarified, the description is the purpose and no memo.
    as_listed = rows["700032"]
    assert (as_listed["payee_name"], as_listed["purpose"], as_listed["memo_text"]) == (
        "POS PURCHASE SAM SAMPLE",
        "Campaign work",
        None,
    )
    assert (as_listed["date"], as_listed["report_type"], as_listed["file_num"]) == (
        date(2024, 1, 15),
        "72",
        800002,
    )
    # A candidate's own committee credits its candidate, and a ballot question's none.
    assert (as_listed["candidate_id"], rows["700036"]["candidate_id"]) == ("MA-90001", None)
    assert {row["parent_source_record_id"] for row in rows.values()} == {None}


def test_a_measure_is_a_state_question_of_the_cycle(silver: dict[SilverTable, Rows]) -> None:
    assert {
        key: (row["number"], row["title"], row["election_date"])
        for key, row in silver["ballot_measure"].items()
    } == {
        "MA-2024-question-1": (1, "An Example Measure", date(2024, 11, 5)),
        "MA-2024-question-2": (2, "Another Example Measure", date(2024, 11, 5)),
    }


def test_a_committee_on_two_measures_is_on_a_side_of_each(silver: dict[SilverTable, Rows]) -> None:
    assert {key: row["side"] for key, row in silver["ballot_measure_committee"].items()} == {
        "MA-2024-question-1 MA-90400": "support",
        "MA-2024-question-1 MA-90401": "oppose",
        "MA-2024-question-2 MA-90400": "support",
    }


def test_a_non_committees_payments_are_on_the_measure_and_side_its_report_names(
    silver: dict[SilverTable, Rows],
) -> None:
    """Left out: 500002 of 600003, a bill not paid, which has the id of another report's payment;
    500005, on a regional question; 500006, on a local one; and 500007, of the 2022 cycle.
    600003 is dated the January after the election, so is still about 2024's measure."""
    spending = silver["ballot_measure_spending"]

    assert {
        key: (row["measure_id"], row["side"], row["amount"], row["payee_name"])
        for key, row in spending.items()
    } == {
        "500002": ("MA-2024-question-1", "support", Decimal(250), "Example Mail House"),
        "500003": ("MA-2024-question-2", "oppose", Decimal(45), "Example Mail House"),
        "500004": ("MA-2024-question-2", "oppose", Decimal(15), "Example Print Shop"),
    }
    assert (spending["500003"]["spender_id"], spending["500003"]["spender_name"]) == (
        "MA-90100",
        "Examplia Teachers PAC",
    )
    assert (spending["500003"]["date"], spending["500003"]["file_num"]) == (
        date(2024, 10, 12),
        600003,
    )
    # A spender with no filer number has an id made from its organization key.
    key = hashlib.sha256(b"EXAMPLIANS FOR PROGRESS").hexdigest()[:12]
    assert spending["500002"]["spender_id"] == f"MA-x{key}"


def test_a_measure_with_no_question_number_fails_the_build(store: R2, tmp_path: Path) -> None:
    put_bronze(store, edits={"ballot_measures.json": (b'"Question 2: ', b'"')})

    with pytest.raises(BadResponse, match="'Another Example Measure' gives no question number"):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


@pytest.mark.parametrize(
    ("member", "old", "new", "check"),
    [
        (
            "ballot_measures.json",
            b'"receiptsYtdNumeric": 150.0',
            b'"receiptsYtdNumeric": 150.01',
            "silver_ballot_measure_committee_receipts.sql",
        ),
        (
            "misc-reports.txt",
            b"\t60.0000\t",
            b"\t95.0000\t",
            "silver_ballot_measure_spending_report.sql",
        ),
        (
            "misc-reports.txt",
            b'"Supported"\t250',
            b'"Neutral"\t250',
            "silver_ballot_measure_side.sql",
        ),
        ("misc-reports.txt", b'"STATE"\t2\t', b'"STATE"\t3\t', "silver_ballot_measure_side.sql"),
    ],
    ids=[
        "a committee's receipts",
        "a report's payments",
        "a side that is neither",
        "a measure not listed",
    ],
)
def test_ballot_measure_money_that_does_not_tie_out_fails_the_build(
    store: R2, tmp_path: Path, member: str, old: bytes, new: bytes, check: str
) -> None:
    put_bronze(store, edits={member: (old, new)})

    with pytest.raises(ChecksFailed, match=check):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


def test_a_deposit_report_missing_from_the_files_fails_the_build(store: R2, tmp_path: Path) -> None:
    """90001's gifts are on it, and their year-end report still counts them."""
    [deposit] = [
        line
        for line in fixture("reports.txt").splitlines(keepends=True)
        if line.startswith(b"800001\t")
    ]
    put_bronze(store, edits={"reports.txt": (deposit, b"")})

    with pytest.raises(ChecksFailed, match="silver_reported_total_receipts.sql"):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


def test_a_bank_payment_missing_from_the_files_fails_the_build(store: R2, tmp_path: Path) -> None:
    """Their year-end report still counts it."""
    [payment] = [
        line
        for line in fixture("report-items.txt").splitlines(keepends=True)
        if line.startswith(b"700005\t")
    ]
    put_bronze(store, edits={"report-items.txt": (payment, b"")})

    with pytest.raises(ChecksFailed, match="silver_spending_year_end.sql"):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


@pytest.mark.parametrize(
    ("member", "old", "new", "check"),
    [
        (
            "all_filers.txt",
            b'90100\t"P"',
            b'90100\t"Q"',
            "silver_committee_account_type.sql",
        ),
        ("all_filers.txt", b"90100\t", b"90101\t", "silver_committee_account_type.sql"),
        ("reports.txt", b'"City Councilor"', b'"Dog Officer"', "silver_candidate_office.sql"),
    ],
    ids=["an account type", "a filer the filers file lacks", "an office"],
)
def test_a_value_the_maps_do_not_know_fails_the_build(
    store: R2, tmp_path: Path, member: str, old: bytes, new: bytes, check: str
) -> None:
    put_bronze(store, edits={member: (old, new)})

    with pytest.raises(ChecksFailed, match=check):
        transform(store, tmp_path)

    assert store.list_keys("silver/") == []


def test_a_transform_with_a_year_file_missing_says_to_extract(store: R2, tmp_path: Path) -> None:
    put_bronze(store)
    store.delete_prefix(paths.bronze_dir(CYCLE, "reports_2024", "MA"))

    with pytest.raises(FileNotFoundError, match="no reports_2024 in MA 2024's bronze"):
        transform(store, tmp_path)


def test_a_candidate_stands_in_the_race_for_their_latest_reports_seat(
    silver: dict[SilverTable, Rows],
) -> None:
    """90001 ran in the special for a House seat. 90002 was on Amesbury's 2023 ballot for mayor and
    90006, whose account names the same office, was not. 90004's city elected no council, and 90005
    is a mayoral account in a year its city did not vote: neither account makes a race."""
    stands = {key: (row["race_id"], row["on_ballot"]) for key, row in silver["candidate"].items()}

    assert stands == {
        "MA-90001": ("MA-2024-H-349-special", None),
        "MA-90002": ("MA-2024-mayor-4007", True),
        "MA-90003": ("MA-2024-S-105", None),
        "MA-90004": (None, None),
        "MA-90005": (None, None),
        "MA-90006": ("MA-2024-mayor-4007", False),
    }


@pytest.fixture
def seats_cli(
    store: R2, migrated_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """The CLI over the fixture's bronze and a migrated database; its `DATA_DIR`."""
    put_bronze(store)
    point_cli_at(monkeypatch, conninfo=migrated_db, data_dir=tmp_path, bucket=store.bucket)
    monkeypatch.setenv("SQL_DIR", str(REPO_ROOT / "sql"))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_seats_writes_the_races_and_records_the_accounts_in_none(
    store: R2, migrated_db: str, seats_cli: Path
) -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with psycopg.connect(migrated_db) as conn:
        conn.cursor().executemany(
            "INSERT INTO app.unmatched_filing VALUES (2024, %s, 'H', 'MA', '99', %s)",
            # The FEC's own, and a state filer who has a race now.
            [("H4MA99001", now), ("MA-90002", now)],
        )

    result = CliRunner().invoke(
        cli.app,
        ["seats", "--jurisdiction", "MA", "--cycle", "2024", "--report", "--build-id", BUILD],
    )

    assert result.exit_code == 0, result.output
    assert "H: 161 races (1 special)" in result.output
    assert "mayor: 1 races (0 special)" in result.output
    assert "unmatched: MA-90005 mayor MA-4016" in result.output
    assert "2 unmatched filings recorded" in result.output
    with psycopg.connect(migrated_db) as conn:
        recorded = conn.execute(
            "SELECT candidate_id, office, state, district FROM app.unmatched_filing ORDER BY 1"
        ).fetchall()
    assert recorded == [
        ("H4MA99001", "H", "MA", "99"),
        ("MA-90004", "city_council", "MA", "5035"),
        ("MA-90005", "mayor", "MA", "4016"),
    ]
    part = f"{paths.silver_partition('race', CYCLE, BUILD, 'MA')}/{paths.part(0)}"
    local = store.download_to(part, seats_cli / "race.parquet")
    with duckdb.connect() as con:
        found = con.execute(
            "SELECT race_id, slug FROM read_parquet(?, hive_partitioning = false)"
            " WHERE is_special OR office = 'mayor' ORDER BY race_id",
            [str(local)],
        ).fetchall()
    assert found == [
        ("MA-2024-H-349-special", "ma/2024/house/6th-worcester-special"),
        ("MA-2024-mayor-4007", "ma/2024/mayor/amesbury"),
    ]


def test_a_ballot_list_never_fetched_says_to_extract(store: R2, tmp_path: Path) -> None:
    """Without it the cycle would silently have no mayoral race."""
    put_bronze(store)
    store.delete_prefix(paths.bronze_dir(CYCLE, "ballot_flags_mayoral_2023", "MA"))

    with pytest.raises(FileNotFoundError, match="no ballot_flags_mayoral_2023 in MA 2024's bronze"):
        transform(store, tmp_path)


def test_a_cycle_not_begun_has_its_calendar_and_needs_no_lists(store: R2, tmp_path: Path) -> None:
    """OCPF answers no flags for a year not begun."""
    # The next even year at least two away, so neither of its years has begun.
    this_year = datetime.now(UTC).year
    cycle = this_year + 2 + this_year % 2
    with duckdb.connect() as con:
        seats.register(con, states.Inputs(store, cycle, tmp_path, tmp_path))
        [(races, specials)] = con.execute(
            "SELECT count(*), count(*) FILTER (is_special) FROM race"
        ).fetchall()

    assert (races, specials) == (214 if cycle % 4 == 2 else 208, 0)
