"""Paper filings from docquery, by file number (every-FEC-dollar spec §9, ADR-0018, NEU-3157).

FEC's bulk files name every filing they hold a row of by its `FILE_NUM`. Most are in the electronic
archive (`fec.archive`); a paper filing is not, and FEC's paper archive holds almost none since
2019 (NEU-2181, Q9a: 1,800 filings for 2024, where FEC's API counts 33,547). docquery serves each
paper filing by its number, `<docquery>/paper/posted/<FILE_NUM>.fec`, in FEC's paper format
(`P3.4`; NEU-2181, Q1). Without them R1 counts the electronic original of a report that was amended
on paper (144 committees, $4.0M of 2024's, Q6d).

`extract_paper` fetches the numbers it is given, each into bronze as downloaded
(`bronze/paper/<file number>/<download date>.fec`); which numbers is the transform side's question
(`transform.paper`): those a cycle's bulk files name that neither the electronic archive nor bronze
holds. A number docquery serves no filing for (a 404, or an answer that is no filing) is logged and
left: it may be tried again, a few hundred requests, on the next run.
"""

import logging
import shutil
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from fundlens import paths
from fundlens.fec.extract import (
    CHUNK_BYTES,
    LAST_MODIFIED,
    SIZE,
    TIMEOUT_SECONDS,
    DownloadError,
    Sleep,
    request,
    with_retries,
)
from fundlens.r2 import R2

log = logging.getLogger(__name__)

# Filings are fetched this many at a time: docquery is one small file each, and FEC's site is not
# one to hit hard.
FETCHERS = 4
# What opens a `.fec` file: its `HDR` record, possibly quoted or after a byte-order mark.
_HEADER = b"HDR"


class NotPosted(Exception):
    """docquery has no paper filing under the number: it answered 404, or with something that is
    no filing."""


@dataclass(frozen=True)
class PaperFiling:
    """One file number's outcome: the bronze object that holds its filing, or None where docquery
    serves none."""

    file_num: int
    key: str | None


def paper_url(docquery_url: str, file_num: int) -> str:
    """Where docquery serves paper filing `file_num`."""
    return f"{docquery_url.rstrip('/')}/paper/posted/{file_num}.fec"


def _download(url: str, dest: Path) -> dict[str, str]:
    """Stream `url` to `dest`, which appears only once the file is whole (via a `.part` file); the
    object metadata bronze keeps for it. Raises `NotPosted` for a 404 or an answer that is no
    filing."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    try:
        with urlopen(request(url, "GET"), timeout=TIMEOUT_SECONDS) as response:
            declared = response.headers.get("Content-Length")
            modified = response.headers.get("Last-Modified")
            with partial.open("wb") as out:
                shutil.copyfileobj(response, out, CHUNK_BYTES)
        received = partial.stat().st_size
        if declared is not None and received != int(declared):
            raise DownloadError(f"{url}: got {received} of {declared} bytes")
        with partial.open("rb") as written:
            head = written.read(16).lstrip(b"\xef\xbb\xbf\"' \r\n")
        if not head.upper().startswith(_HEADER):
            raise NotPosted(f"{url}: not a filing")
    except HTTPError as exc:
        partial.unlink(missing_ok=True)
        if exc.code == 404:
            raise NotPosted(f"{url}: 404") from exc
        raise
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(dest)
    metadata = {SIZE: str(received)}
    if modified:
        metadata[LAST_MODIFIED] = modified
    return metadata


def _fetch_one(
    file_num: int,
    store: R2,
    *,
    docquery_url: str,
    data_dir: Path,
    today: date,
    sleep: Sleep,
) -> PaperFiling:
    url = paper_url(docquery_url, file_num)
    key = paths.bronze_paper_filing(file_num, today)
    local = paths.local_path(data_dir, key)
    try:
        metadata = with_retries(f"GET {url}", lambda: _download(url, local), sleep)
        store.put(key, local, metadata=metadata)
    except NotPosted as exc:
        log.info("%s: docquery has no paper filing", exc)
        return PaperFiling(file_num, None)
    finally:
        # Even when the upload fails: a filing never stays on the box.
        local.unlink(missing_ok=True)
        local.with_name(local.name + ".part").unlink(missing_ok=True)
    log.info("paper filing %d downloaded to %s", file_num, key)
    return PaperFiling(file_num, key)


def extract_paper(
    file_nums: Iterable[int],
    store: R2,
    *,
    docquery_url: str,
    data_dir: Path,
    today: date,
    sleep: Sleep = time.sleep,
) -> list[PaperFiling]:
    """Fetch each paper filing of `file_nums` from docquery into bronze, in the order given."""

    def fetch(number: int) -> PaperFiling:
        return _fetch_one(
            number, store, docquery_url=docquery_url, data_dir=data_dir, today=today, sleep=sleep
        )

    with ThreadPoolExecutor(FETCHERS) as pool:
        return list(pool.map(fetch, list(file_nums)))
