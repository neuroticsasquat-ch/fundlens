"""Raw electronic filings as FEC writes them, for the reader's tests (`fec.raw_filings`, NEU-3153).

A filing is a `.fec` file: one record a line, its fields separated by the FS byte, the first the
record's name. A record here is given as the positions it fills (`{3: "A1", 21: "10.50"}`), the
way FEC's column lists number them from 1, and padded with empty fields to its width in format
8.4: SA 45, SC 38, SC1 48, SC2 17, SD 20, F3X 123, F3 93. `day_zip` zips filings as the archive's
day zips are, one `<file number>.fec` each.

A paper filing (`fec.paper`, NEU-3157) is FEC's keying of a paper report, in a format of its own:
`paper_filing_file` and the `paper_*` records write one as docquery serves it (format P3.4: `HDR`,
the format, the vendor; F3X 125 fields, SA 24, SB 33).
"""

import csv
import io
import zipfile
from collections.abc import Mapping, Sequence

FS = "\x1c"
# Each record type's width in format 8.4's list, and what an 8.5 record keeps of it (NEU-2181, Q3).
WIDTH = {
    "SA": 45,
    "SC": 38,
    "SC1": 48,
    "SC2": 17,
    "SD": 20,
    "F3X": 123,
    "F3": 93,
    "F3P": 206,
    "F3L": 27,
    "F99": 15,
}


def record(kind: str, name: str, at: Mapping[int, str] | None = None) -> str:
    """One record of `kind` (`SA`, `F3X`), named `name` on its line (`SA11AI`, `F3XN`), with the
    fields `at` gives by position and the rest empty."""
    cells = [""] * WIDTH[kind]
    cells[0] = name
    for position, value in (at or {}).items():
        cells[position - 1] = value
    return FS.join(cells)


def quoted(line: str) -> str:
    """`line` as some filers' software writes it: every field wrapped in double quotes, an empty
    one too (NEU-3311)."""
    return FS.join(f'"{cell}"' for cell in line.split(FS))


def header(version: str = "8.4", amends: int | None = None) -> str:
    """The `HDR` line: format version, and for an amendment `FEC-<file number>` of the filing it
    amends and its amendment number."""
    rpt_id, rpt_number = (f"FEC-{amends}", "1") if amends else ("", "")
    return FS.join(["HDR", "FEC", version, "fundlens tests", "1.0", rpt_id, rpt_number, ""])


def cover_f3x(
    committee: str,
    *,
    form: str = "F3XN",
    report: str = "Q2",
    start: str = "20240401",
    end: str = "20240630",
    signed: str = "20240715",
) -> str:
    """A Form 3X cover: report code (10), coverage (14, 15) and date signed (22)."""
    return record(
        "F3X",
        form,
        {2: committee, 10: report, 14: start, 15: end, 22: signed},
    )


def cover_f3(
    committee: str,
    *,
    form: str = "F3N",
    report: str = "Q2",
    start: str = "20240401",
    end: str = "20240630",
    signed: str = "20240715",
) -> str:
    """A Form 3 cover: report code (12), coverage (16, 17) and date signed (23)."""
    return record("F3", form, {2: committee, 12: report, 16: start, 17: end, 23: signed})


def cover_f3l(
    committee: str,
    *,
    form: str = "F3LN",
    report: str = "MY",
    start: str = "20240101",
    end: str = "20240630",
    signed: str = "20240715",
) -> str:
    """A Form 3L cover: report code (12), coverage (16, 17) and date signed (27)."""
    return record("F3L", form, {2: committee, 12: report, 16: start, 17: end, 27: signed})


def schedule_a(
    committee: str,
    tran_id: str,
    amount: str,
    *,
    line: str = "SA11AI",
    last: str = "DONOR",
    first: str = "PAT",
    memo: str = "",
    back_ref: str = "",
    employer: str = "ACME",
    entity: str = "IND",
) -> str:
    """An itemized receipt: transaction id (3), back reference (4), entity (6), name (8, 9), city
    (15), state (16), zip (17), date (20), amount (21), employer (24), occupation (25), memo code
    (43)."""
    return record(
        "SA",
        line,
        {
            2: committee,
            3: tran_id,
            4: back_ref,
            6: entity,
            8: last,
            9: first,
            15: "TOWSON",
            16: "MD",
            17: "21204",
            20: "20240512",
            21: amount,
            24: employer,
            25: "CLERK",
            43: memo,
        },
    )


def loan(committee: str, tran_id: str, amount: str, balance: str) -> str:
    """A Schedule C loan: transaction id (3), lender (6), amount (19) and balance (21)."""
    return record(
        "SC", "SC/10", {2: committee, 3: tran_id, 6: "FIRST BANK", 19: amount, 21: balance}
    )


def debt(committee: str, tran_id: str, balance: str) -> str:
    """A Schedule D debt: transaction id (3), creditor (5), balance at close (20)."""
    return record("SD", "SD10", {2: committee, 3: tran_id, 5: "A VENDOR", 20: balance})


def bundled(committee: str, tran_id: str, amount: str, *, name: str = "A LOBBYIST LLC") -> str:
    """A Form 3L bundled contribution: a Schedule A line named `SA3L`, its organization name (7)
    and bundled amount (21)."""
    return record("SA", "SA3L", {2: committee, 3: tran_id, 6: "ORG", 7: name, 21: amount})


def filing_file(version: str, lines: Sequence[str | bytes], *, amends: int | None = None) -> bytes:
    """The bytes of one `.fec` file: its header, then `lines` (text, or bytes for a line that is
    not UTF-8)."""
    out = header(version, amends).encode() + b"\r\n"
    for line in lines:
        out += (line.encode() if isinstance(line, str) else line) + b"\r\n"
    return out


def day_zip(filings: Mapping[int, bytes], *, extra: Mapping[str, bytes] | None = None) -> bytes:
    """A day zip: each filing as `<file number>.fec`, and any other file `extra` names."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for number, body in filings.items():
            archive.writestr(f"{number}.fec", body)
        for name, body in (extra or {}).items():
            archive.writestr(name, body)
    return buffer.getvalue()


# A format before 6 (2007's filings are 5.3) separates fields by commas and quotes text that holds
# one, and its header names a delimiter before the report id (NEU-3158).
COMMA_WIDTH = {"F3X": 107, "SA": 44}


def comma_line(fields: Sequence[str]) -> str:
    """One line of a comma-separated filing: fields joined by commas, text with a comma quoted."""
    out = io.StringIO()
    csv.writer(out, lineterminator="").writerow(fields)
    return out.getvalue()


def comma_record(kind: str, name: str, at: Mapping[int, str] | None = None) -> str:
    """One record of format 5.3, as `record` writes one of 8.4: the positions `at` gives (FEC's
    5.3 list numbers them from 1), padded to the record's width."""
    cells = [""] * COMMA_WIDTH[kind]
    cells[0] = name
    for position, value in (at or {}).items():
        cells[position - 1] = value
    return comma_line(cells)


def comma_cover_f3x(
    committee: str,
    *,
    form: str = "F3XN",
    report: str = "YE",
    start: str = "20070701",
    end: str = "20071231",
) -> str:
    """A format 5.3 Form 3X cover: committee (2), report code (11) and coverage (15, 16). Its date
    signed is the 107th field, past the 50 the reader reads."""
    return comma_record("F3X", form, {2: committee, 11: report, 15: start, 16: end})


def comma_schedule_a(committee: str, tran_id: str, amount: str, *, name: str = "DONOR, PAT") -> str:
    """A format 5.3 itemized receipt: contributor's name (4), amount (16), transaction id (34)."""
    return comma_record("SA", "SA11AI", {2: committee, 4: name, 16: amount, 34: tran_id})


def comma_filing_file(
    lines: Sequence[str], *, version: str = "5.3", amends: int | None = None
) -> bytes:
    """The bytes of one comma-separated `.fec` file: a header of format 5's shape (a name
    delimiter, then the report id and number), then `lines`."""
    rpt_id, rpt_number = (f"FEC-{amends}", "1") if amends else ("", "")
    head = comma_line(["HDR", "FEC", version, "FECfile", "5.3.1.0(f16)", "", rpt_id, rpt_number])
    return ("\r\n".join([head, *lines]) + "\r\n").encode()


# Each record type's width in paper format P3.4's list.
PAPER_WIDTH = {"F3X": 125, "F3": 95, "SA": 24, "SB": 33}


def paper_record(kind: str, name: str, at: Mapping[int, str] | None = None) -> str:
    """One record of a paper filing: as `record`, at paper format P3.4's widths."""
    cells = [""] * PAPER_WIDTH[kind]
    cells[0] = name
    for position, value in (at or {}).items():
        cells[position - 1] = value
    return FS.join(cells)


def paper_cover_f3x(
    committee: str,
    *,
    form: str = "F3XN",
    report: str = "Q2",
    start: str = "20240401",
    end: str = "20240630",
    signed: str = "20240715",
) -> str:
    """A paper Form 3X cover: report code (10), coverage (13, 14) and the treasurer's date (20)."""
    return paper_record("F3X", form, {2: committee, 10: report, 13: start, 14: end, 20: signed})


def paper_schedule_a(committee: str, amount: str, *, line: str = "SA11AI") -> str:
    """A paper itemized receipt: name (4, 5), city (11), state (12), zip (13), date (14), employer
    (16), occupation (17), aggregate (20) and amount (21). A paper line has no transaction id."""
    return paper_record(
        "SA",
        line,
        {
            2: committee,
            4: "DONOR",
            5: "PAT",
            11: "TOWSON",
            12: "MD",
            13: "21204",
            14: "20240512",
            16: "ACME",
            17: "CLERK",
            20: amount,
            21: amount,
        },
    )


def paper_schedule_b(committee: str, amount: str) -> str:
    """A paper disbursement: payee (3), date (14) and amount (28)."""
    return paper_record("SB", "SB29", {2: committee, 3: "US BANK", 14: "20240201", 28: amount})


def paper_filing_file(lines: Sequence[str], *, version: str = "P3.4") -> bytes:
    """The bytes of one paper `.fec` file: `HDR`, the format, the vendor and a number, then
    `lines`. FEC's paper filings have no header field naming a filing they amend."""
    header_line = FS.join(["HDR", version, "Data Capture System", "1234", "", "", ""])
    return ("\r\n".join([header_line, *lines]) + "\r\n").encode()
