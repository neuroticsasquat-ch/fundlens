"""`fundlens extract --jurisdiction MA`: one cycle's OCPF files into bronze (state foundation spec
§4; NEU-3124).

A bulk zip is checked with a HEAD as FEC's are (`fec.extract`): unchanged, nothing is fetched.
Otherwise it is downloaded, checked (each member is there with its columns, and reads), and
uploaded to `bronze/jurisdiction=MA/cycle=<c>/<file>/<download date>.zip` with the source's
`Last-Modified` and size. One that fails fails the step.

An API response has neither, so every run fetches it and keeps it as `<download date>.json`, once
its shape is checked. One that fails or is malformed is not kept and does not fail the step: it is
reported to Bugsink, and the newest good copy stays the one read (`newest_bronze`).

No state bronze stays on disk: a transform downloads what it reads.
"""

import json
import logging
import shutil
import time
import zipfile
from collections.abc import Mapping
from datetime import UTC, date, datetime
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

import duckdb
import sentry_sdk

from fundlens import markers, paths
from fundlens.fec.extract import (
    CHUNK_BYTES,
    TIMEOUT_SECONDS,
    DownloadError,
    Sleep,
    Source,
    with_retries,
)
from fundlens.r2 import R2
from fundlens.settings import Settings
from fundlens.states.base import BadCycle, Extracted
from fundlens.states.ma.catalogue import (
    ApiFile,
    BadResponse,
    BulkZip,
    check_cycle,
    files,
    read_tsv,
)

log = logging.getLogger(__name__)

JURISDICTION = "MA"
# Names no one and nothing (spec §4).
USER_AGENT = "data-extract/1.0"


class BadFile(Exception):
    """A bulk zip that is whole and is not what the catalogue says: no retry can help."""


def newest_bronze(store: R2, cycle: int, file: str) -> str | None:
    """The newest bronze object of (cycle, file), which is the newest good copy of it: what fails
    its check is never written."""
    # Keys end in an ISO download date, so key order is download order.
    keys = sorted(store.list_keys(paths.bronze_dir(cycle, file, JURISDICTION)))
    return keys[-1] if keys else None


def read_responses(store: R2, cycle: int, name: str) -> list[object]:
    """The newest good copy of each of both years' API responses `<name>_<year>`. OCPF may have
    none for a year not begun, so only a year begun must have a copy."""
    this_year = datetime.now(UTC).year
    found: list[object] = []
    for year in (cycle - 1, cycle):
        file = f"{name}_{year}"
        key = newest_bronze(store, cycle, file)
        if key is not None:
            found.append(json.loads(store.get(key)))
        elif year <= this_year:
            raise FileNotFoundError(
                f"no {file} in {JURISDICTION} {cycle}'s bronze: run extract first"
            )
    return found


def _request(url: str, method: str = "GET") -> Request:
    return Request(url, method=method, headers={"User-Agent": USER_AGENT})


def _head(url: str) -> Source:
    with urlopen(_request(url, "HEAD"), timeout=TIMEOUT_SECONDS) as response:
        return Source.from_headers(url, response.headers)


def _count_rows(file: BulkZip, path: Path, work: Path) -> dict[str, int]:
    """Each member's records; raises `BadFile` when one is missing, lacks a column or does not
    read."""
    rows: dict[str, int] = {}
    with zipfile.ZipFile(path) as archive, duckdb.connect() as con:
        for member, columns in file.members.items():
            if member not in archive.namelist():
                raise BadFile(f"{file.path}: no {member}")
            extracted = Path(archive.extract(member, work))
            try:
                table = read_tsv(extracted)
                if missing := set(columns) - set(con.sql(f"SELECT * FROM {table}").columns):
                    raise BadFile(f"{file.path}: {member} lacks {', '.join(sorted(missing))}")
                [(count,)] = con.execute(f"SELECT count(*) FROM {table}").fetchall()
            except duckdb.Error as exc:
                raise BadFile(f"{file.path}: {member} does not read: {exc}") from exc
            finally:
                extracted.unlink(missing_ok=True)
            rows[member] = count
    return rows


def _download(url: str, dest: Path) -> Source:
    with urlopen(_request(url), timeout=TIMEOUT_SECONDS) as response:
        # This response's own headers, not the HEAD's: the file may have changed in between.
        source = Source.from_headers(url, response.headers)
        with dest.open("wb") as out:
            shutil.copyfileobj(response, out, CHUNK_BYTES)
    received = dest.stat().st_size
    if received != source.size:
        raise DownloadError(f"{url}: got {received} of {source.size} bytes")
    if not zipfile.is_zipfile(dest):
        raise DownloadError(f"{url}: not a zip")
    return source


def _extract_zip(
    file: BulkZip,
    cycle: int,
    store: R2,
    *,
    base_url: str,
    work: Path,
    today: date,
    sleep: Sleep,
) -> Extracted:
    url = f"{base_url}/{file.path}"
    remote = with_retries(f"HEAD {url}", lambda: _head(url), sleep)
    newest = newest_bronze(store, cycle, file.name)
    if newest is not None and Source.from_metadata(store.metadata(newest)) == remote:
        log.info("%s %d unchanged since %s", file.name, cycle, newest)
        return Extracted(file.name, newest, downloaded=False)
    local = work / f"{file.name}.zip"
    source = with_retries(f"GET {url}", lambda: _download(url, local), sleep)
    rows = _count_rows(file, local, work)
    key = paths.bronze_zip(cycle, file.name, today, JURISDICTION)
    store.put(key, local, metadata=source.metadata())
    local.unlink()
    log.info("%s %d downloaded to %s (%d bytes)", file.name, cycle, key, source.size)
    return Extracted(file.name, key, downloaded=True, rows=rows)


def _fetch(file: ApiFile, url: str) -> tuple[bytes, int]:
    """The response's bytes and how many records it holds."""
    with urlopen(_request(url), timeout=TIMEOUT_SECONDS) as response:
        body = response.read()
    try:
        value: object = json.loads(body)
    except ValueError as exc:
        # Cut short, or an error page served as a success: worth another try.
        raise DownloadError(f"{url}: not JSON") from exc
    return body, file.records(value)


def _extract_response(
    file: ApiFile,
    cycle: int,
    store: R2,
    *,
    base_url: str,
    today: date,
    sleep: Sleep,
) -> Extracted:
    url = f"{base_url}/{file.path}"
    try:
        body, count = with_retries(f"GET {url}", lambda: _fetch(file, url), sleep)
    except (OSError, HTTPException, DownloadError, BadResponse) as exc:
        newest = newest_bronze(store, cycle, file.name)
        return Extracted(file.name, newest, downloaded=False, problem=str(exc))
    key = paths.bronze_json(cycle, file.name, today, JURISDICTION)
    store.put(key, body)
    log.info("%s %d downloaded to %s (%d records)", file.name, cycle, key, count)
    rows: Mapping[str, int] = {file.name: count}
    return Extracted(file.name, key, downloaded=True, rows=rows)


def _report(cycle: int, results: list[Extracted]) -> None:
    """One event for Bugsink naming every response not kept: the step carries on, so nothing else
    reports them."""
    failed = [
        f"{result.file}: {result.problem}" + ("" if result.key else " (no earlier copy)")
        for result in results
        if result.problem is not None
    ]
    if not failed:
        return
    message = (
        f"{JURISDICTION} extract {cycle}: {len(failed)} API responses not kept: {'; '.join(failed)}"
    )
    log.warning("%s", message)
    sentry_sdk.capture_message(message, level="error")


def extract(
    cycle: int,
    store: R2,
    *,
    build_id: str,
    data_dir: Path,
    settings: Settings,
    today: date | None = None,
    sleep: Sleep = time.sleep,
) -> list[Extracted]:
    """Every file of the cycle's catalogue into bronze, then the `extracted` marker of
    `build_id`. Raises `BadCycle` for a cycle not built, before anything is fetched."""
    started_at = datetime.now(UTC)
    today = today or started_at.date()
    if why := check_cycle(cycle, today):
        raise BadCycle(why)
    paths.parse_build_id(build_id)
    work = paths.scratch_dir(data_dir) / f"extract-{JURISDICTION}-{cycle}-{build_id}"
    work.mkdir(parents=True, exist_ok=True)
    results: list[Extracted] = []
    try:
        for file in files(cycle, today.year):
            match file:
                case BulkZip():
                    result = _extract_zip(
                        file,
                        cycle,
                        store,
                        base_url=settings.ocpf_bulk_url,
                        work=work,
                        today=today,
                        sleep=sleep,
                    )
                case ApiFile():
                    result = _extract_response(
                        file,
                        cycle,
                        store,
                        base_url=settings.ocpf_api_url,
                        today=today,
                        sleep=sleep,
                    )
            results.append(result)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _report(cycle, results)
    markers.write(
        "extracted",
        store,
        cycle=cycle,
        build_id=build_id,
        started_at=started_at,
        finished_at=datetime.now(UTC),
        # Extract writes files, not rows; transform counts those.
        row_counts={},
        jurisdiction=JURISDICTION,
        not_kept=tuple(result.file for result in results if result.problem is not None),
    )
    return results
