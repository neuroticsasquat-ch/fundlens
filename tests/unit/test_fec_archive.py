"""FEC's day archive: parsing a bucket listing and selecting days from it (spec §9, NEU-3152)."""

from datetime import date

import pytest

from fundlens import paths
from fundlens.fec.archive import ListedDay, in_window, parse_listing
from fundlens.fec.extract import DownloadError, Source
from fundlens.fec.files import ARCHIVES

ELECTRONIC = ARCHIVES["electronic"]
PREFIX = ELECTRONIC.prefix


# One listed object: its key, size and last-modified, any of which a test may leave out.
Listed = tuple[str | None, int | None, str | None]


def listing(*objects: Listed, next_token: str | None = None) -> bytes:
    """A ListObjectsV2 answer: each object's key, size and last-modified; `None` leaves one out."""
    contents = ""
    for key, size, modified in objects:
        contents += "<Contents>"
        if key is not None:
            contents += f"<Key>{key}</Key>"
        if modified is not None:
            contents += f"<LastModified>{modified}</LastModified>"
        if size is not None:
            contents += f"<Size>{size}</Size>"
        contents += "</Contents>"
    token = f"<NextContinuationToken>{next_token}</NextContinuationToken>" if next_token else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        f"<IsTruncated>{str(next_token is not None).lower()}</IsTruncated>{token}{contents}"
        "</ListBucketResult>"
    ).encode()


def day(name: str, size: int = 10, modified: str = "2026-11-05T20:02:05.000Z") -> Listed:
    return (f"{PREFIX}{name}.zip", size, modified)


def test_a_listing_gives_each_days_name_date_key_size_and_last_modified() -> None:
    days, token = parse_listing(
        listing(day("20240101", 215680, "2017-09-05T18:19:22.000Z")), ELECTRONIC
    )

    assert token is None
    assert days == [
        ListedDay(
            "20240101",
            date(2024, 1, 1),
            f"{PREFIX}20240101.zip",
            Source("2017-09-05T18:19:22.000Z", 215680),
        )
    ]


def test_a_second_zip_and_a_range_zip_are_days_like_any_other() -> None:
    days, _ = parse_listing(
        listing(day("20240101_2"), day("19970620-20010201"), day("20010201-20010403")), ELECTRONIC
    )

    assert [(d.name, d.day) for d in days] == [
        ("20240101_2", date(2024, 1, 1)),
        ("19970620-20010201", date(1997, 6, 20)),
        ("20010201-20010403", date(2001, 2, 1)),
    ]


def test_a_key_that_is_not_a_day_zip_is_skipped() -> None:
    days, _ = parse_listing(
        listing(
            (PREFIX, 0, "2017-09-05T18:19:22.000Z"),
            (f"{PREFIX}20240101.nofiles.zip", 22, "2017-09-05T18:19:22.000Z"),
            (f"{PREFIX}readme.txt", 5, "2017-09-05T18:19:22.000Z"),
            day("20240102"),
            day("20241399"),
        ),
        ELECTRONIC,
    )

    assert [d.name for d in days] == ["20240102"]


def test_a_known_other_file_is_skipped_quietly_and_any_other_key_is_warned_of(
    caplog: pytest.LogCaptureFixture,
) -> None:
    modified = "2017-09-05T18:19:22.000Z"
    with caplog.at_level("WARNING", logger="fundlens.fec.archive"):
        days, _ = parse_listing(
            listing(
                (f"{PREFIX}eFilingFormats.zip", 5, modified),
                (f"{PREFIX}efile readme.txt", 5, modified),
                (f"{PREFIX}surprise.txt", 5, modified),
                day("20240102"),
            ),
            ELECTRONIC,
        )

    assert [d.name for d in days] == ["20240102"]
    assert [r.getMessage() for r in caplog.records] == [
        f"{PREFIX}surprise.txt: not a day zip, skipped"
    ]


def test_a_truncated_listing_gives_the_next_pages_token() -> None:
    _, token = parse_listing(listing(day("20240101"), next_token="abc/+="), ELECTRONIC)

    assert token == "abc/+="


@pytest.mark.parametrize(
    "object_",
    [
        (None, 10, "2023-01-01T00:00:00.000Z"),
        (f"{PREFIX}20240101.zip", None, "2023-01-01T00:00:00.000Z"),
        (f"{PREFIX}20240101.zip", 10, None),
    ],
)
def test_a_listed_object_without_its_key_size_or_last_modified_is_refused(object_: Listed) -> None:
    with pytest.raises(DownloadError):
        parse_listing(listing(object_), ELECTRONIC)


def test_the_day_range_includes_both_ends_and_dates_a_range_zip_by_its_first_day() -> None:
    days, _ = parse_listing(
        listing(
            day("19970620-20010201"),
            day("20221231"),
            day("20230101"),
            day("20230101_2"),
            day("20230115"),
            day("20230116"),
        ),
        ELECTRONIC,
    )

    assert [d.name for d in in_window(days, date(2023, 1, 1), date(2023, 1, 15))] == [
        "20230101",
        "20230101_2",
        "20230115",
    ]
    assert [d.name for d in in_window(days, date(1997, 6, 20), date(1997, 6, 20))] == [
        "19970620-20010201"
    ]


def test_the_window_starts_on_2023_01_01_by_default() -> None:
    assert ELECTRONIC.first_day == date(2023, 1, 1)


def test_a_day_zip_is_kept_under_its_own_name_and_download_date() -> None:
    key = paths.bronze_archive_zip("electronic", "20240101_2", date(2026, 12, 20))

    assert key == "bronze/electronic/20240101_2/2026-12-20.zip"
    assert paths.download_date_of(key) == "2026-12-20"
