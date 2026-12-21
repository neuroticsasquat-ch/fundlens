"""Which paper filings a cycle's bulk files name that nothing holds yet (NEU-3157, spec §9).

A bulk file row names the filing it was keyed from by `FILE_NUM`. The electronic archive holds the
electronic filings, and bronze the paper ones already fetched (`fec.paper`); what the bulk files
name beyond them, numbered after the archive's first filing, is a filing FEC holds on paper, and
docquery serves it by number (Q1g of `docs/spikes/raw-electronic-filings.md`: 502 of 2024's, all
paper, 18,579 rows, $5.4M). A number below the archive's first is a filing from before it, and is
not looked for: paper filings before 2019 are not read (the paper archive's, ADR-0018).

The archive's filing numbers are known only once its days are parsed (`fec.raw_filings`), so this
parses the days bronze holds that are not yet, which the transform then finds read; the bulk files
are read from bronze as the transform reads them.
"""

import logging
import shutil
from datetime import date
from pathlib import Path

import duckdb

from fundlens import paths
from fundlens.fec import raw_filings
from fundlens.fec.files import files_for
from fundlens.r2 import R2
from fundlens.transform.runner import Limits, connect, fetch_bulk, register_bulk

log = logging.getLogger(__name__)

# The bulk files whose rows carry the number of the filing they were keyed from, `FILE_NUM`.
NAMING_FILES = ("indiv", "oth", "pas2", "oppexp")


def missing_file_nums(
    con: duckdb.DuckDBPyConnection, files: list[str], held: set[int]
) -> list[int]:
    """The filing numbers the bulk files `files` (views of `con`) name that are in no row of
    `electronic_filing`, are not in `held`, and come after the archive's first filing; in number
    order. Empty where `electronic_filing` has no row: nothing then says what is electronic."""
    if not files:
        return []
    named = " UNION ".join(
        f"SELECT DISTINCT FILE_NUM AS filing FROM {name} WHERE FILE_NUM > 0" for name in files
    )
    rows = con.execute(
        f"SELECT filing FROM ({named}) AS named"
        " WHERE filing > (SELECT min(filing) FROM electronic_filing)"
        " AND filing NOT IN (SELECT filing FROM electronic_filing) ORDER BY filing"
    ).fetchall()
    return [number for (number,) in rows if number not in held]


def paper_filings_to_fetch(store: R2, cycle: int, *, limits: Limits, data_dir: Path) -> list[int]:
    """The paper filings `cycle`'s bulk files name that bronze lacks and the archive does not hold,
    by file number. Reads, as the transform does, the electronic days of bronze from January 1 of
    the year before `cycle` and the cycle's bulk files; nothing stays on disk after."""
    scratch = paths.scratch_dir(data_dir)
    work = scratch / f"extract-paper-{cycle}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        with connect(limits, scratch) as reading:
            reading.execute("SET preserve_insertion_order = false")
            days = raw_filings.ensure_parsed(reading, store, since=date(cycle - 1, 1, 1), work=work)
        with connect(limits, scratch) as con:
            if not raw_filings.register_electronic_filings(con, store, days, work=work):
                log.info("paper %d: no electronic filing in bronze to tell paper from", cycle)
                return []
            naming = [file for file in files_for(cycle) if file.name in NAMING_FILES]
            for file in naming:
                register_bulk(
                    con, file, fetch_bulk(store, cycle, file, data_dir=data_dir, work=work)
                )
            held = set(raw_filings.newest_paper(store))
            return missing_file_nums(con, [file.name for file in naming], held)
    finally:
        shutil.rmtree(work, ignore_errors=True)
