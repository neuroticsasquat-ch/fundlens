"""A stand-in for OCPF, Massachusetts' regulator: the year, filers and outside-spending zips of
its bulk store and the JSON of its API, from the invented fixtures of `tests/fixtures/ocpf/`.

One fake is both addresses (`OCPF_BULK_URL` and `OCPF_API_URL`). It is `FakeFec`'s server, so it
answers HEAD with `Last-Modified` and `Content-Length`, logs every request, and `failures` and
`serve_path` break a file as they do there.
"""

import io
import zipfile
from functools import cache
from pathlib import Path

from tests.fake_fec import ZIP, FakeFec

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ocpf"
JSON = "application/json; charset=utf-8"

# The members of each bulk zip.
YEAR_MEMBERS = ("reports.txt", "report-items.txt")
FILER_MEMBERS = ("all_filers.txt", "candidates.txt", "pacs.txt", "lpcs.txt")
SPENDING_MEMBERS = ("misc-reports.txt", "misc-report-items.txt")


@cache
def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def zip_of(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return buffer.getvalue()


def fixture_zip(members: tuple[str, ...]) -> bytes:
    return zip_of({name: fixture(name) for name in members})


def year_path(year: int) -> str:
    return f"/ocpf-{year}-reports.zip"


# Each API response of one year, by the name of its bronze file less the year: its path and its
# fixture.
YEARLY_API = {
    "ballot_measures": ("/reports/ballotQuestions/byQuestion/{}", "ballot_measures.json"),
    "ballot_flags_statewide": ("/reports/statewide/ytd/{}?onBallot=true", "ballot_flags.json"),
    "ballot_flags_county": ("/reports/county/ytd/{}?onBallot=true", "ballot_flags.json"),
    "ballot_flags_mayoral": ("/reports/mayoral/depository/{}?onBallot=true", "mayoral.json"),
    "ballot_flags_council": ("/reports/cc/ytd/{}?onBallot=true", "ballot_flags.json"),
    "special_elections": ("/reports/specialelections/{}", "special_elections.json"),
}


def api_path(name: str, year: int) -> str:
    return YEARLY_API[name][0].format(year)


class FakeOcpf(FakeFec):
    def publish(self, cycle: int) -> None:
        """Every file of `cycle`'s two years, as OCPF serves it."""
        for year in (cycle - 1, cycle):
            self.serve_path(year_path(year), fixture_zip(YEAR_MEMBERS), content_type=ZIP)
            for path, name in YEARLY_API.values():
                self.serve_path(path.format(year), fixture(name), content_type=JSON)
        self.serve_path("/ocpf-filers.zip", fixture_zip(FILER_MEMBERS))
        self.serve_path("/independent-spending-report-data.zip", fixture_zip(SPENDING_MEMBERS))
        self.serve_path("/districts", fixture("districts.json"), content_type=JSON)
