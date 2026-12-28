"""Step completion markers written to MinIO (spec §5.1)."""

import json
from datetime import UTC, datetime

import pytest

from fundlens import markers, paths
from fundlens.r2 import R2
from fundlens.resolve import runner

BUILD = "20261102T030000Z"
STATE_BUILD = "20261109T030000Z"
STARTED = datetime(2026, 11, 2, 3, 0, 0, tzinfo=UTC)
FINISHED = datetime(2026, 11, 2, 3, 12, 30, 500000, tzinfo=UTC)


def test_a_written_marker_exists_and_carries_the_contract_fields(store: R2) -> None:
    assert not markers.exists("transformed", store, cycle=2026, build_id=BUILD)

    markers.write(
        "transformed",
        store,
        cycle=2026,
        build_id=BUILD,
        started_at=STARTED,
        finished_at=FINISHED,
        row_counts={"committee": 17_000, "contribution": 40_000_000},
    )

    assert markers.exists("transformed", store, cycle=2026, build_id=BUILD)
    body = json.loads(store.get(paths.marker(2026, BUILD, "transformed")))
    assert body == {
        "build_id": BUILD,
        "step": "transformed",
        "cycle": 2026,
        "started_at": "2026-11-02T03:00:00Z",
        "finished_at": "2026-11-02T03:12:30.500000Z",
        "row_counts": {"committee": 17_000, "contribution": 40_000_000},
        "duration_s": 750.5,
    }


def test_read_returns_what_write_wrote(store: R2) -> None:
    written = markers.write(
        "loaded",
        store,
        cycle=2024,
        build_id=BUILD,
        started_at=STARTED,
        finished_at=FINISHED,
        row_counts={},
    )

    assert markers.read("loaded", store, cycle=2024, build_id=BUILD) == written


def test_a_marker_names_the_responses_a_states_extract_did_not_keep(store: R2) -> None:
    written = markers.write(
        "extracted",
        store,
        cycle=2026,
        build_id=STATE_BUILD,
        started_at=STARTED,
        finished_at=FINISHED,
        row_counts={},
        jurisdiction="MA",
        not_kept=("districts",),
    )

    read = markers.read("extracted", store, cycle=2026, build_id=STATE_BUILD, jurisdiction="MA")
    assert read == written
    assert written.not_kept == ("districts",)


def test_a_step_that_has_not_finished_has_no_marker(store: R2) -> None:
    markers.write(
        "extracted",
        store,
        cycle=2026,
        build_id=BUILD,
        started_at=STARTED,
        finished_at=FINISHED,
        row_counts={},
    )

    assert markers.read("transformed", store, cycle=2026, build_id=BUILD) is None
    assert not markers.exists("extracted", store, cycle=2026, build_id="20261109T030000Z")


def test_a_federal_and_a_state_build_of_one_cycle_are_read_back_apart(store: R2) -> None:
    builds = {"US": BUILD, "MA": STATE_BUILD}
    for jurisdiction, build_id in builds.items():
        store.put(
            f"{paths.silver_partition('committee', 2024, build_id, jurisdiction)}/{paths.part(0)}",
            jurisdiction.encode(),
        )
        markers.write(
            "transformed",
            store,
            cycle=2024,
            build_id=build_id,
            started_at=STARTED,
            finished_at=FINISHED,
            row_counts={},
            jurisdiction=jurisdiction,
        )
        markers.write_live(store, {2024: build_id}, jurisdiction)

    for jurisdiction, build_id in builds.items():
        assert markers.read_live(store, jurisdiction) == {2024: build_id}
        marker = markers.read(
            "transformed", store, cycle=2024, build_id=build_id, jurisdiction=jurisdiction
        )
        assert marker is not None and marker.build_id == build_id
        [key] = store.list_keys(paths.silver_cycle_dir("committee", 2024, jurisdiction))
        assert store.get(key) == jurisdiction.encode()
    # Neither is found under the other's jurisdiction.
    assert not markers.exists("transformed", store, cycle=2024, build_id=STATE_BUILD)
    assert not markers.exists("transformed", store, cycle=2024, build_id=BUILD, jurisdiction="MA")
    # Resolution reads every marker of the bucket, and takes federal builds alone.
    assert runner.transformed_builds(store) == {2024: BUILD}


def test_a_publish_of_one_jurisdiction_leaves_the_others_live_builds(store: R2) -> None:
    markers.write_live(store, {2024: BUILD})
    markers.write_live(store, {2024: STATE_BUILD}, "MA")
    markers.write_live(store, {2024: BUILD}, "NY")

    markers.write_live(store, {2026: STATE_BUILD})
    assert markers.read_live(store) == {2026: STATE_BUILD}
    assert markers.read_live(store, "MA") == {2024: STATE_BUILD}

    # A state with no live build left leaves the manifest.
    markers.write_live(store, {}, "MA")
    assert json.loads(store.get(paths.LIVE_BUILDS)) == {
        "cycles": {"2026": STATE_BUILD},
        "jurisdictions": {"NY": {"2024": BUILD}},
    }


def test_a_manifest_written_before_jurisdictions_reads_as_federal_only(store: R2) -> None:
    before = b'{"cycles":{"2024":"20261102T030000Z","2026":"20261109T030000Z"}}'
    store.put(paths.LIVE_BUILDS, before)

    assert markers.read_live(store) == {2024: BUILD, 2026: STATE_BUILD}
    assert markers.read_live(store, "MA") == {}


def test_the_manifest_refuses_a_malformed_jurisdiction(store: R2) -> None:
    with pytest.raises(ValueError, match="jurisdiction"):
        markers.read_live(store, "ma")
    with pytest.raises(ValueError, match="jurisdiction"):
        markers.write_live(store, {2024: BUILD}, "ma")
