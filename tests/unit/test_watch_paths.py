"""`deploy/watch-paths.txt` covers everything the image is built from (deploy hardening spec §4.5).

Coolify deploys a resource only when a merge changes a file matching one of its watch paths. A
`COPY` source with no line in the list would ship only when some other listed file changed too, so
the image would silently lag `main`. The file is matched here with `PurePosixPath.full_match`, where
`*` stops at `/` and `**` crosses it: stricter than Coolify's `fnmatch`, whose `*` crosses `/` too,
so a path this test finds covered is one Coolify deploys on. That Coolify matches with `fnmatch` is
what the two merges of NEU-2715 prove on the box (spec §3.6).
"""

import shlex
from collections.abc import Callable
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parents[2]
WATCH_PATHS = REPO / "deploy" / "watch-paths.txt"
DOCKERFILE = REPO / "Dockerfile"

# The stages Coolify's image is built from: `prod` and the `base` it starts from. `dev` is local.
DEPLOYED_STAGES = {"base", "prod"}

# What decides a deploy without being copied into the image.
DEPLOY_FILES = {
    "Dockerfile",
    ".dockerignore",
    "docker-compose.prod.yml",
    "docker-compose.worker.yml",
}


@cache
def watch_paths() -> list[str]:
    return WATCH_PATHS.read_text().splitlines()


@cache
def dockerfile() -> str:
    return DOCKERFILE.read_text()


def is_repo_dir(source: str) -> bool:
    return (REPO / source).is_dir()


def copy_sources(dockerfile: str, stages: set[str]) -> list[str]:
    """The build-context sources of the `COPY` and `ADD` instructions in `stages`."""
    sources: list[str] = []
    stage: str | None = None
    for line in dockerfile.replace("\\\n", " ").splitlines():
        words = shlex.split(line, comments=True)
        if not words:
            continue
        instruction = words[0].upper()
        if instruction == "FROM":
            lowered = [word.lower() for word in words]
            stage = words[lowered.index("as") + 1] if "as" in lowered else None
        elif instruction in {"COPY", "ADD"} and stage in stages:
            flags = [word for word in words[1:] if word.startswith("--")]
            if any(flag.startswith("--from=") for flag in flags):
                continue  # From another stage or image, not from the repository.
            arguments = [word for word in words[1:] if not word.startswith("--")]
            sources.extend(arguments[:-1])  # The last argument is the destination.
    return sources


def covered(path: str, patterns: list[str]) -> bool:
    return any(PurePosixPath(path).full_match(pattern) for pattern in patterns)


def coolify_matches(path: str, patterns: list[str]) -> bool:
    """As Coolify's `fnmatch` without flags: the looser reading, for paths that must not deploy."""
    return any(fnmatchcase(path, pattern) for pattern in patterns)


def uncovered(
    dockerfile: str, patterns: list[str], is_dir: Callable[[str], bool] = is_repo_dir
) -> list[str]:
    """Each `COPY` source no pattern covers. A directory is probed with a file two levels down,
    whether or not the `COPY` gives it a trailing slash."""
    missing: list[str] = []
    for source in copy_sources(dockerfile, DEPLOYED_STAGES):
        directory = source.rstrip("/")
        probe = f"{directory}/probe/probe.py" if source.endswith("/") or is_dir(source) else source
        if not covered(probe, patterns):
            missing.append(source)
    return missing


def test_every_copy_source_of_the_deployed_stages_is_watched() -> None:
    # The parser found the stages, so an empty result below is not a parse that saw nothing.
    assert {"src/", "sql/", "docs/dataset/", "pyproject.toml"} <= set(
        copy_sources(dockerfile(), DEPLOYED_STAGES)
    )
    assert uncovered(dockerfile(), watch_paths()) == []


def test_the_files_that_define_a_deploy_are_watched() -> None:
    assert DEPLOY_FILES <= set(watch_paths())


def test_the_list_has_one_pattern_to_a_line() -> None:
    patterns = watch_paths()

    # Coolify takes every line as a pattern: no blanks, comments or padding to paste in.
    assert all(pattern and pattern == pattern.strip() for pattern in patterns)
    assert not any(pattern.startswith(("#", "!")) for pattern in patterns)


def test_a_new_copy_in_prod_is_reported() -> None:
    dockerfile = "FROM python AS base\nCOPY a.txt ./\n\nFROM base AS prod\nCOPY newdir/ newdir/\n"

    assert uncovered(dockerfile, ["a.txt", "src/**"]) == ["newdir/"]


def test_a_directory_copied_without_a_trailing_slash_is_probed_as_a_directory() -> None:
    dockerfile = "FROM python AS prod\nCOPY sql sql\nCOPY a.txt ./\n"

    assert uncovered(dockerfile, ["sql", "a.txt"], is_dir=lambda s: s == "sql") == ["sql"]
    assert uncovered(dockerfile, ["sql/**", "a.txt"], is_dir=lambda s: s == "sql") == []


def test_the_dev_stage_and_other_stages_copies_are_ignored() -> None:
    dockerfile = (
        "FROM python AS base\n"
        "FROM base AS dev\nCOPY tests/ tests/\n"
        "FROM base AS prod\nCOPY --from=builder /out /out\nCOPY --chown=1:1 src/ src/\n"
    )

    assert copy_sources(dockerfile, DEPLOYED_STAGES) == ["src/"]


def test_docs_outside_the_dataset_are_not_watched() -> None:
    patterns = watch_paths()

    assert coolify_matches("docs/dataset/README.md", patterns)
    for path in (
        "docs/runbooks/weekly.md",
        "docs/specs/x.md",
        "frontend/src/main.tsx",
        "tests/unit/test_run.py",
        ".github/workflows/ci.yml",
        "CLAUDE.md",
        "CONTEXT.md",
    ):
        assert not coolify_matches(path, patterns), path
