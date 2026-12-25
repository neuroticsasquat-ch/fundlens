"""A stand-in for FEC's bulk-download server, since tests never reach the network (spec §12).

Serves the files a test gives it, zips and CSVs, over real HTTP on localhost, with the
`Last-Modified`, `Content-Length` and `Content-Type` FEC's S3 bucket sends, and logs every
request so a test can assert what was (and was not) downloaded.
"""

import io
import threading
import zipfile
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC
from email.utils import parsedate_to_datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self
from urllib.parse import parse_qs, urlsplit

# What FEC's bucket sent for a 2024 file on the day this was written.
LAST_MODIFIED = "Fri, 30 Oct 2026 05:43:50 GMT"
ZIP = "application/zip"
CSV = "text/csv"
# Where FEC's bucket keeps the electronic archive; the fake is its root (FEC_ARCHIVE_URL).
ELECTRONIC = "/bulk-downloads/electronic/"


def zipped(member: str, text: str | bytes) -> bytes:
    """A zip holding one file, as FEC's bulk zips do."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, text)
    return buffer.getvalue()


class FakeFec:
    def __init__(self) -> None:
        # URL path → (body, Last-Modified, Content-Type).
        self.files: dict[str, tuple[bytes, str, str]] = {}
        # URL path → statuses to answer GETs with, in order, before serving the file.
        self.failures: dict[str, list[int]] = {}
        # (method, path) of every request, in arrival order.
        self.requests: list[tuple[str, str]] = []
        # Every `User-Agent` a request has given.
        self.agents: set[str] = set()
        # Keys a bucket listing answers with at most per page, FEC's own being 1,000.
        self.page_size = 1000
        self.url = ""

    def serve(
        self, cycle: int, name: str, body: bytes | None = None, last_modified: str = LAST_MODIFIED
    ) -> str:
        """Publish `<name><yy>.zip` for `cycle`; its URL path."""
        return self.serve_path(
            f"/{cycle}/{name}{cycle % 100:02d}.zip",
            body or zipped(f"{name}.txt", f"{name}|{cycle}\n"),
            last_modified=last_modified,
        )

    def serve_path(
        self,
        path: str,
        body: bytes,
        *,
        content_type: str = ZIP,
        last_modified: str = LAST_MODIFIED,
    ) -> str:
        """Publish `body` at URL path `path` (`/2024/sample_2024.csv`); the path."""
        self.files[path] = (body, last_modified, content_type)
        return path

    def serve_day(
        self, name: str, body: bytes | None = None, last_modified: str = LAST_MODIFIED
    ) -> str:
        """Publish the electronic archive's day zip `name` (`20240101`, `20240101_2`); its path."""
        return self.serve_path(
            f"{ELECTRONIC}{name}.zip",
            body or zipped("1.fec", f"filing|{name}\n"),
            last_modified=last_modified,
        )

    def gets(self) -> list[str]:
        """The paths of every GET that was not a bucket listing."""
        return [
            path for method, path in self.requests if method == "GET" and "list-type" not in path
        ]

    def listings(self) -> list[str]:
        """The query of every bucket listing asked for."""
        return [
            urlsplit(path).query
            for method, path in self.requests
            if method == "GET" and "list-type" in path
        ]

    def _listing(self, query: str) -> bytes:
        """S3's ListObjectsV2 answer for `query`: the served paths under its prefix, paged."""
        params = parse_qs(query)
        prefix = params["prefix"][0]
        keys = sorted(path.removeprefix("/") for path in self.files)
        keys = [key for key in keys if key.startswith(prefix)]
        start = int(params["continuation-token"][0]) if "continuation-token" in params else 0
        page = keys[start : start + self.page_size]
        truncated = start + self.page_size < len(keys)
        contents = ""
        for key in page:
            body, last_modified, _ = self.files["/" + key]
            stamp = parsedate_to_datetime(last_modified).astimezone(UTC)
            contents += (
                f"<Contents><Key>{escape(key)}</Key>"
                f"<LastModified>{stamp:%Y-%m-%dT%H:%M:%S}.000Z</LastModified>"
                f"<Size>{len(body)}</Size></Contents>"
            )
        token = f"<NextContinuationToken>{start + self.page_size}</NextContinuationToken>"
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f"<Prefix>{escape(prefix)}</Prefix><KeyCount>{len(page)}</KeyCount>"
            f"<IsTruncated>{str(truncated).lower()}</IsTruncated>"
            f"{token if truncated else ''}{contents}</ListBucketResult>"
        ).encode()

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self) -> None:
                self._answer(with_body=False)

            def do_GET(self) -> None:
                self._answer(with_body=True)

            def _answer(self, *, with_body: bool) -> None:
                fake.requests.append((self.command, self.path))
                fake.agents.add(self.headers.get("User-Agent", ""))
                if "list-type" in self.path:
                    listing = fake._listing(urlsplit(self.path).query)  # pyright: ignore[reportPrivateUsage]
                    self.send_response(200)
                    self.send_header("Content-Type", "application/xml")
                    self.send_header("Content-Length", str(len(listing)))
                    self.end_headers()
                    if with_body:
                        self.wfile.write(listing)
                    return
                pending = fake.failures.get(self.path)
                if with_body and pending:
                    self.send_error(pending.pop(0))
                    return
                if self.path not in fake.files:
                    self.send_error(404)
                    return
                body, last_modified, content_type = fake.files[self.path]
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Last-Modified", last_modified)
                self.end_headers()
                if with_body:
                    self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                pass

        return Handler

    @contextmanager
    def running(self) -> Generator[Self]:
        server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.url = f"http://127.0.0.1:{server.server_address[1]}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield self
        finally:
            server.shutdown()
            server.server_close()
