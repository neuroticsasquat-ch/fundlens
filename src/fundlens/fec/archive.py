"""`fundlens extract-archive`: FEC's daily electronic-filing archive into R2 bronze (spec §9;
ADR-0002, ADR-0018).

The archive is a zip per day, not per cycle, so it is not one of the bulk files `extract` reads.
Its days are found by listing FEC's public bucket anonymously (`list-type=2`, under the archive's
prefix), each key with its size and `Last-Modified`, and downloaded from the bucket by key:
`www.fec.gov`'s redirect answered 0-byte bodies for 915 day zips under load (NEU-2181, Q1).

A day is downloaded when bronze has no object for it, or when its newest object's size or
`Last-Modified`, as FEC served them, differ from the listing's: FEC rewrites old days in bursts and
adds filings to them (Q1c, Q1j). The new download is a new dated object, beside the old
(`bronze/electronic/<day>/<download date>.zip`), and a day listed as it was is not fetched again.

A day is the zip's own name: `20240101`, `20240101_2` for the day's later zip, or a range zip's
`19970620-20010201`. The window is a range of those days' dates, a range zip's being its first:
the 2023-01-01 window by default (`DayArchive.first_day`), up to the run's day.

Zips go to R2 and never stay on the box (ADR-0002): each is dropped from disk once uploaded.
"""

import logging
import re
import shutil
import time
import zipfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.message import Message
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree

from fundlens import paths
from fundlens.fec.extract import (
    CHUNK_BYTES,
    TIMEOUT_SECONDS,
    DownloadError,
    Sleep,
    Source,
    request,
    with_retries,
)
from fundlens.fec.files import DayArchive
from fundlens.r2 import R2

log = logging.getLogger(__name__)

# Namespace of S3's ListObjectsV2 answer.
_S3 = "{http://s3.amazonaws.com/doc/2006-03-01/}"
# A day zip's name below the archive's prefix; its first eight digits are the day it is for. A key
# that does not match (`20240101.nofiles.zip`, a folder's own key) is not a day.
_DAY_KEY = re.compile(r"(?P<name>(?P<day>\d{8})(?:_2|-\d{8})?)\.zip")
# How `Last-Modified` is written in a listing, which a download's header is written as too.
_LISTED_TIME = "%Y-%m-%dT%H:%M:%S.000Z"
# Bronze's newest object of each listed day is read this many at a time.
_CHECKERS = 8


@dataclass(frozen=True)
class ListedDay:
    """One day zip as FEC's bucket lists it."""

    name: str
    day: date
    key: str
    source: Source


@dataclass(frozen=True)
class ExtractedDay:
    """One day's outcome: the bronze object that now holds its newest zip, and whether it was
    downloaded this run."""

    name: str
    key: str
    downloaded: bool


def parse_listing(body: bytes, archive: DayArchive) -> tuple[list[ListedDay], str | None]:
    """The day zips of one page of a bucket listing, and the token of the next page, if any.

    A key that is not a day zip is skipped (the listing is of the archive's prefix), with a warning
    unless it is one of the archive's known `other_files`; a key whose first eight digits are not a
    date is skipped with a warning.
    """
    root = ElementTree.fromstring(body)
    days: list[ListedDay] = []
    for item in root.iter(f"{_S3}Contents"):
        key = item.findtext(f"{_S3}Key")
        size = item.findtext(f"{_S3}Size")
        modified = item.findtext(f"{_S3}LastModified")
        if key is None or size is None or modified is None:
            raise DownloadError(f"a listed object lacks its key, size or last-modified: {key}")
        name = key.removeprefix(archive.prefix)
        match = _DAY_KEY.fullmatch(name)
        if match is None:
            if key != archive.prefix and name not in archive.other_files:
                log.warning("%s: not a day zip, skipped", key)
            continue
        try:
            day = datetime.strptime(match["day"], "%Y%m%d").date()
        except ValueError:
            log.warning("%s: not a date, skipped", key)
            continue
        days.append(ListedDay(match["name"], day, key, Source(modified, int(size))))
    truncated = root.findtext(f"{_S3}IsTruncated") == "true"
    return days, root.findtext(f"{_S3}NextContinuationToken") if truncated else None


def list_days(
    archive: DayArchive, bucket_url: str, *, sleep: Sleep = time.sleep
) -> list[ListedDay]:
    """Every day zip FEC's bucket lists for `archive`, in key order."""
    days: list[ListedDay] = []
    token: str | None = None
    while True:
        query = {"list-type": "2", "prefix": archive.prefix}
        if token is not None:
            query["continuation-token"] = token
        url = f"{bucket_url.rstrip('/')}/?{urlencode(query)}"
        page, token = with_retries(f"LIST {url}", lambda u=url: _get_listing(u, archive), sleep)
        days.extend(page)
        if token is None:
            return days


def _get_listing(url: str, archive: DayArchive) -> tuple[list[ListedDay], str | None]:
    with urlopen(request(url, "GET"), timeout=TIMEOUT_SECONDS) as response:
        body = response.read()
    try:
        return parse_listing(body, archive)
    except ElementTree.ParseError as exc:
        # A page cut short or an error page: worth another try.
        raise DownloadError(f"{url}: not a bucket listing ({exc})") from exc


def in_window(days: Iterable[ListedDay], since: date, until: date) -> list[ListedDay]:
    """The days dated from `since` to `until`, both included."""
    return [day for day in days if since <= day.day <= until]


def _listed_time(headers: Message, url: str) -> str:
    """`Last-Modified` as a listing writes it, from a download's HTTP date."""
    stamp = headers.get("Last-Modified")
    if not stamp:
        raise DownloadError(f"{url}: no Last-Modified")
    return parsedate_to_datetime(stamp).astimezone(UTC).strftime(_LISTED_TIME)


def _download(url: str, dest: Path) -> Source:
    """Stream `url` to `dest`, which appears only once the zip is whole (via a `.part` file).

    The source returned is this response's own, not the listing's: the day may have been rewritten
    since it was listed, and bronze must record what it holds.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    try:
        with urlopen(request(url, "GET"), timeout=TIMEOUT_SECONDS) as response:
            size = response.headers.get("Content-Length")
            if size is None:
                raise DownloadError(f"{url}: no Content-Length")
            source = Source(_listed_time(response.headers, url), int(size))
            with partial.open("wb") as out:
                shutil.copyfileobj(response, out, CHUNK_BYTES)
        received = partial.stat().st_size
        if received != source.size:
            raise DownloadError(f"{url}: got {received} of {source.size} bytes")
        if not zipfile.is_zipfile(partial):
            raise DownloadError(f"{url}: not a zip")
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(dest)
    return source


def _newest_by_day(store: R2, archive: DayArchive) -> dict[str, tuple[str, int]]:
    """Bronze's newest object of each day: its key and size, one listing for every day."""
    newest: dict[str, tuple[str, int]] = {}
    # Keys end in an ISO download date, so key order is download order.
    for listed in sorted(store.list_objects(f"bronze/{archive.name}/"), key=lambda o: o.key):
        name = listed.key.split("/")[-2]
        newest[name] = (listed.key, listed.size)
    return newest


def _is_current(store: R2, day: ListedDay, held: tuple[str, int] | None) -> bool:
    """Whether bronze's newest object for `day` is what FEC lists now."""
    if held is None or held[1] != day.source.size:
        return False
    return Source.from_metadata(store.metadata(held[0])) == day.source


def extract_archive(
    archive: DayArchive,
    store: R2,
    *,
    bucket_url: str,
    data_dir: Path,
    today: date,
    since: date | None = None,
    until: date | None = None,
    sleep: Sleep = time.sleep,
) -> list[ExtractedDay]:
    """Bring each day of `archive` dated `since` to `until` into bronze, unless bronze already
    holds what FEC lists for it. `since` defaults to the archive's first day, `until` to `today`.

    Writes no marker: the archive is no cycle's step.
    """
    since = archive.first_day if since is None else since
    until = today if until is None else until
    if since > until:
        raise ValueError(f"{since} is after {until}")
    # Nothing legitimate is on the box: a crashed run's half-done download is a day zip's size.
    shutil.rmtree(paths.local_path(data_dir, f"bronze/{archive.name}"), ignore_errors=True)
    wanted = in_window(list_days(archive, bucket_url, sleep=sleep), since, until)
    held = _newest_by_day(store, archive)
    with ThreadPoolExecutor(_CHECKERS) as pool:

        def check(day: ListedDay) -> bool:
            return _is_current(store, day, held.get(day.name))

        current = list(pool.map(check, wanted))
    results: list[ExtractedDay] = []
    for day, unchanged in zip(wanted, current, strict=True):
        if unchanged:
            results.append(ExtractedDay(day.name, held[day.name][0], downloaded=False))
            continue
        key = paths.bronze_archive_zip(archive.name, day.name, today)
        local = paths.local_path(data_dir, key)
        url = f"{bucket_url.rstrip('/')}/{day.key}"
        try:
            source = with_retries(f"GET {url}", lambda u=url, p=local: _download(u, p), sleep)
            store.put(key, local, metadata=source.metadata())
        finally:
            # Even when the upload fails: a day zip never stays on the box.
            local.unlink(missing_ok=True)
            local.with_name(local.name + ".part").unlink(missing_ok=True)
        log.info("%s %s downloaded to %s (%d bytes)", archive.name, day.name, key, source.size)
        results.append(ExtractedDay(day.name, key, downloaded=True))
    return results
