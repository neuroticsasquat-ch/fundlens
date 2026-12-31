"""The `fundlens` command line: one entry point for every pipeline step and service (spec §5.1).

Each step arrives with its own ticket as a subcommand on `app`, wrapped in `step`. This module
owns the shared callback, which handles `--version` and sets up logging and crash reporting
before any subcommand runs, the `step` wrapper itself, `run` (every step, in order), `health`,
`api` and the hidden `crash-test` the Coolify runbook fires.

`extract`, `seats`, `transform`, `resolve`, `validate`, `load`, `publish` and `run` take
`--jurisdiction`, `US` unless named (state foundation spec §3.1). A state with no package
(`fundlens.states`) is a usage error, raised while the options are parsed: ahead of `step`, so it
pushes no monitor; so is one whose package has no such step yet.
"""

import functools
import logging
from collections import Counter
from collections.abc import Callable, Collection, Generator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import boto3
import psycopg
import sentry_sdk
import typer
import uvicorn
from botocore.config import Config
from botocore.exceptions import ClientError
from opentelemetry import trace

from fundlens import __version__, markers, paths, pipeline, states
from fundlens.api.app import openapi_json
from fundlens.fec import archive as fec_archive
from fundlens.fec import extract as fec_extract
from fundlens.fec import paper as fec_paper
from fundlens.fec.files import ARCHIVES, CATALOGUE, current_cycle
from fundlens.heartbeat import Heartbeat, JobFamily, heartbeat_for
from fundlens.load import compare as gold_compare
from fundlens.load import gold as gold_load
from fundlens.logging import configure_logging
from fundlens.publish import cloudflare
from fundlens.publish import dataset as dataset_publish
from fundlens.publish import gold as gold_publish
from fundlens.r2 import R2
from fundlens.resolve import adjudicate as adjudication
from fundlens.resolve import diagnose as diagnosis
from fundlens.resolve import join_check, overrides
from fundlens.resolve import runner as resolution
from fundlens.resolve import validate as validation
from fundlens.settings import Settings, get_settings
from fundlens.telemetry import hide_locals, init_sentry, known_release, pipeline_integrations
from fundlens.transform import paper as paper_candidates
from fundlens.transform import runner
from fundlens.transform import seats as seat_calendar
from fundlens.transform import state as state_transform

if TYPE_CHECKING:
    # The stubs are a dev dependency, absent from the prod image. A local variable's
    # annotation is never evaluated, so naming it below costs nothing at runtime.
    from mypy_boto3_s3 import S3Client

log = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

app = typer.Typer(no_args_is_help=True, add_completion=False)

HEALTH_TIMEOUT_SECONDS = 5


def _known_jurisdiction(value: str) -> str:
    known = [paths.FEDERAL, *sorted(states.STATES)]
    if value not in known:
        raise typer.BadParameter(f"{value!r} has no package; known: {', '.join(known)}")
    return value


def _state_step(
    step_of: Callable[[states.State], object],
) -> Callable[[typer.Context, str], str]:
    """`_known_jurisdiction` for a command that runs for a state only where `step_of` its package
    is not None."""

    def check(ctx: typer.Context, value: str) -> str:
        known = _known_jurisdiction(value)
        if known != paths.FEDERAL and step_of(states.STATES[known]) is None:
            raise typer.BadParameter(f"`{ctx.info_name}` does not run for {value} yet")
        return value

    return check


_JURISDICTION_HELP = "Whose data: US (the FEC) or a state with a package."
Jurisdiction = Annotated[str, typer.Option(help=_JURISDICTION_HELP, callback=_known_jurisdiction)]
Extracting = Annotated[
    str, typer.Option(help=_JURISDICTION_HELP, callback=_state_step(lambda state: state.extract))
]
# `seats` and `transform`, and `resolve`, `validate`, `load` and `publish` of what they built.
Transforming = Annotated[
    str, typer.Option(help=_JURISDICTION_HELP, callback=_state_step(lambda state: state.register))
]
# No state has this command's step yet.
FederalOnly = Annotated[
    str, typer.Option(help=_JURISDICTION_HELP, callback=_state_step(lambda state: None))
]


def _print_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_print_version,
            is_eager=True,
            help="Print the fundlens version and exit.",
        ),
    ] = False,
) -> None:
    """fundlens: federal campaign finance, by race, with resolved donors."""
    # Eager, so `--version` exits before this body reads settings; every subcommand gets
    # logging and crash reporting configured from the environment.
    settings = get_settings()
    configure_logging(settings.log_level)
    # After logging, so its startup line is emitted.
    init_sentry(settings, pipeline_integrations())


def _exception_summary(exc: BaseException) -> str:
    """The exception type and the first line of its text: an alert, not a traceback."""
    lines = str(exc).strip().splitlines()
    return f"{type(exc).__name__}: {lines[0]}" if lines else type(exc).__name__


@contextmanager
def reporting(name: str, family: JobFamily | None) -> Generator[None]:
    """Report the crash of the block, and only its crash (spec §5.1): what `step` wraps a
    command in, and what `run` wraps itself in, its family known only once its flags are read.

    Starts the job family's heartbeat, runs the block in an OTel span, and pushes `ok` when it
    finishes. On an exception it pushes `fail`, reports the exception once to Bugsink tagged
    `pipeline_mode=<name>`, and re-raises, so the command still fails and whatever started it
    (the Prefect flow, or a shell) hears it too. A block that ends with `typer.Exit` is not a
    crash: it pushes by its exit code and reports nothing. With no `family` there is no push
    monitor, and nothing is pushed.

    Nested, the inner block reports a crash and the outer one does not report it again: the
    SDK's default dedupe integration drops an exception it has just sent, so Bugsink hears it
    once, tagged with the inner name, the step that crashed.
    """
    heartbeat = heartbeat_for(family, get_settings())
    heartbeat.start()
    with sentry_sdk.isolation_scope() as scope:
        scope.set_tag("pipeline_mode", name)
        try:
            # The span records the exception and marks itself failed on the way out.
            # A no-op unless the command runs under `opentelemetry-instrument`.
            with tracer.start_as_current_span(f"fundlens {name}"):
                yield
        except typer.Exit as exc:
            # A deliberate exit (a step skipping work its marker says is done, say), not
            # a crash: the exit code decides the push, and Bugsink hears nothing. Caught
            # ahead of `Exception`, which `typer.Exit` and `typer.Abort` both subclass.
            if exc.exit_code == 0:
                heartbeat.ok(f"{name}: ok")
            else:
                heartbeat.fail(f"{name}: exited {exc.exit_code}")
            raise
        except typer.Abort:
            heartbeat.fail(f"{name}: aborted")
            raise
        except Exception as exc:
            log.exception("step %s failed", name)
            heartbeat.fail(f"{name}: {_exception_summary(exc)}")
            sentry_sdk.capture_exception(exc)
            raise
        finally:
            # The process exits straight after a step; an unflushed event is a lost one.
            sentry_sdk.flush()
    heartbeat.ok(f"{name}: ok")


def step[**P, R](
    name: str, *, family: JobFamily | None = None
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Wrap a pipeline command in `reporting(name, family)`.

    Put it under `@app.command()`, so typer reads the step's own signature.
    """

    def decorate(fn: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with reporting(name, family):
                return fn(*args, **kwargs)

        return wrapper

    return decorate


def _check_postgres(settings: Settings) -> None:
    with psycopg.connect(settings.database_url, connect_timeout=HEALTH_TIMEOUT_SECONDS) as conn:
        conn.execute("SELECT 1")


def _check_r2(settings: Settings) -> None:
    client: S3Client = boto3.client(
        "s3",
        endpoint_url=settings.r2_endpoint,
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key.get_secret_value(),
        region_name="auto",
        config=Config(
            connect_timeout=HEALTH_TIMEOUT_SECONDS,
            read_timeout=HEALTH_TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1},
        ),
    )
    try:
        client.head_bucket(Bucket=settings.r2_bucket)
    except ClientError as exc:
        # A 404 is the store answering and accepting the credentials (bad ones are a 403):
        # reachable. Whether the bucket exists is the pipeline's concern, not the healthcheck's.
        if exc.response.get("Error", {}).get("Code") != "404":
            raise


@app.command()
def health() -> None:
    """Exit 0 iff Postgres and R2 are reachable; the `api` service's healthcheck."""
    settings = get_settings()
    healthy = True
    for service, check in (("postgres", _check_postgres), ("r2", _check_r2)):
        try:
            check(settings)
        except Exception as exc:
            healthy = False
            typer.echo(f"{service}: unreachable ({_exception_summary(exc)})", err=True)
        else:
            typer.echo(f"{service}: ok")
    if not healthy:
        raise typer.Exit(1)


@app.command()
def api(
    host: Annotated[str, typer.Option(help="Interface to bind.")] = "0.0.0.0",
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 8000,
    export_openapi: Annotated[
        bool,
        typer.Option(
            "--export-openapi",
            help="Print the OpenAPI document (the frontend's contract) and exit, serving nothing.",
        ),
    ] = False,
) -> None:
    """Serve the public JSON API (spec §7.2) with uvicorn; the `api` service's command."""
    if export_openapi:
        # Stdout carries only the document: logging is on stderr, so `> openapi.json` is clean.
        typer.echo(openapi_json(get_settings()))
        return
    # Crash reporting is already on from the callback; sentry-sdk enables its FastAPI and
    # Starlette integrations by itself, so an unhandled request error reaches Bugsink.
    uvicorn.run(
        "fundlens.api.app:create_app",
        factory=True,
        host=host,
        port=port,
        # Behind Coolify's Traefik and Cloudflare: take the client and scheme from their headers.
        proxy_headers=True,
        forwarded_allow_ips="*",
        # Keep the callback's JSON logging rather than uvicorn's own formatters.
        log_config=None,
    )


def _new_build_id() -> str:
    return paths.format_build_id(datetime.now(UTC))


def _iso_date(value: str | None, hint: str) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise typer.BadParameter("not a date, YYYY-MM-DD", param_hint=hint) from exc


@app.command("extract-archive")
# No family, like `extract`: a hand run of a wider window must not push the weekly monitor up.
@step("extract-archive")
def extract_archive(
    since: Annotated[
        str | None,
        typer.Option(
            help="The first day to extract, YYYY-MM-DD. Default: 2023-01-01, the window the"
            " weekly run keeps current."
        ),
    ] = None,
    until: Annotated[
        str | None, typer.Option(help="The last day to extract, YYYY-MM-DD. Default: today.")
    ] = None,
) -> None:
    """Download FEC's daily electronic-filing zips into R2 bronze, any day whose size or
    Last-Modified differs from bronze's newest object for it again, as a new dated object
    (spec §9, ADR-0018)."""
    first, last = _iso_date(since, "--since"), _iso_date(until, "--until")
    settings = get_settings()
    try:
        results = fec_archive.extract_archive(
            ARCHIVES["electronic"],
            R2.from_settings(settings),
            bucket_url=settings.fec_archive_url,
            data_dir=settings.data_dir,
            today=_today(),
            since=first,
            until=last,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--since") from exc
    fetched = [day for day in results if day.downloaded]
    typer.echo(f"electronic: {len(results)} days, {len(fetched)} downloaded")
    for day in fetched:
        typer.echo(f"{day.name}: downloaded {day.key}")


@app.command()
# No family: the weekly monitor is `run`'s, the scheduled entry. A backfill extract run by hand
# would otherwise push it up and hide a missed Sunday.
@step("extract")
def extract(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    file: Annotated[
        str | None,
        typer.Option(help=f"Only this file ({', '.join(CATALOGUE)}); writes no marker."),
    ] = None,
    build_id: Annotated[
        str | None,
        typer.Option(help="The build the `extracted` marker is for. Default: one starting now."),
    ] = None,
    jurisdiction: Extracting = paths.FEDERAL,
) -> None:
    """Download the cycle's FEC bulk zips into R2 bronze, skipping any unchanged since the
    last download (spec §5.1). A state's files come from its own regulator."""
    if jurisdiction != paths.FEDERAL:
        if file is not None:
            raise typer.BadParameter("names one of FEC's files", param_hint="--file")
        _extract_state(states.STATES[jurisdiction], cycle, build_id or _new_build_id())
        return
    if file is not None and file not in CATALOGUE:
        raise typer.BadParameter(f"not one of {', '.join(CATALOGUE)}", param_hint="--file")
    if file is not None and CATALOGUE[file].first_cycle > cycle:
        first = CATALOGUE[file].first_cycle
        raise typer.BadParameter(
            f"FEC publishes no {file} file before {first}", param_hint="--file"
        )
    settings = get_settings()
    results = fec_extract.extract(
        cycle,
        R2.from_settings(settings),
        build_id=build_id or _new_build_id(),
        data_dir=settings.data_dir,
        base_url=settings.fec_bulk_url,
        file=file,
        # The whole cycle's step also fetches the paper filings its files name, before the marker
        # that says it is done.
        before_marker=lambda: _extract_paper(cycle, settings),
    )
    for result in results:
        outcome = "downloaded" if result.downloaded else "unchanged"
        typer.echo(f"{result.file}: {outcome} {result.key}")


def _extract_state(state: states.State, cycle: int, build_id: str) -> None:
    """`extract` for a state: every file of its catalogue, and what became of each."""
    assert state.extract is not None  # `Extracting` refused it otherwise.
    settings = get_settings()
    try:
        results = state.extract(
            cycle,
            R2.from_settings(settings),
            build_id=build_id,
            data_dir=settings.data_dir,
            settings=settings,
        )
    except states.BadCycle as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    for result in results:
        typer.echo(f"{result.file}: {_outcome(result)}")


def _outcome(result: states.Extracted) -> str:
    """One state file's line of `extract`, after its name."""
    if result.problem is not None:
        earlier = f"the newest good copy is {result.key}" if result.key else "no earlier copy"
        return f"failed ({result.problem}); {earlier}"
    if not result.downloaded:
        return f"unchanged {result.key}"
    # A zip's counts are by member; a response's one count is the file's own.
    rows = ", ".join(
        f"{count} rows" if name == result.file else f"{name} {count} rows"
        for name, count in result.rows.items()
    )
    return f"downloaded {result.key} ({rows})"


def _extract_paper(cycle: int, settings: Settings) -> None:
    """Fetch the paper filings `cycle`'s bulk files name that bronze lacks and the electronic
    archive does not hold, from docquery into bronze (NEU-3157)."""
    store = R2.from_settings(settings)
    wanted = paper_candidates.paper_filings_to_fetch(
        store, cycle, limits=runner.Limits.from_settings(settings), data_dir=settings.data_dir
    )
    fetched = fec_paper.extract_paper(
        wanted,
        store,
        docquery_url=settings.fec_docquery_url,
        data_dir=settings.data_dir,
        today=_today(),
    )
    got = [filing for filing in fetched if filing.key is not None]
    typer.echo(
        f"paper {cycle}: {len(wanted)} filings named by the bulk files in neither archive nor"
        f" bronze, {len(got)} fetched from docquery"
    )


@app.command("extract-paper")
@step("extract-paper")
def extract_paper(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
) -> None:
    """Fetch the paper filings the cycle's bulk files name that neither the electronic archive nor
    bronze holds, by file number from docquery, into R2 bronze (spec §9, ADR-0018). `extract` does
    this itself once the cycle's files are in; this is for a run by hand."""
    _extract_paper(cycle, get_settings())


@app.command()
@step("seats")
def seats(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    report: Annotated[
        bool,
        typer.Option(
            "--report",
            help="Also list the cycle's `cn` filings (a state's candidates) that match no seat, and"
            " record them in app.unmatched_filing.",
        ),
    ] = False,
    build_id: Annotated[
        str | None,
        typer.Option(help="The build the `race` partition is for. Default: one starting now."),
    ] = None,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Generate the cycle's seat calendar and write it as the `race` silver partition
    (spec §5.2). A state's races also come from its ballot flags and special elections, so
    `extract` runs first."""
    if jurisdiction != paths.FEDERAL:
        _seats_state(states.STATES[jurisdiction], cycle, build_id or _new_build_id(), report=report)
        return
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    settings = get_settings()
    store = R2.from_settings(settings)
    build = build_id or _new_build_id()
    if report:
        with psycopg.connect(settings.database_url) as conn:
            try:
                result = seat_calendar.seats(
                    cycle, store, build_id=build, data_dir=settings.data_dir, conn=conn
                )
            except FileNotFoundError as exc:
                typer.echo(f"{exc}: run `fundlens extract --cycle {cycle} --file cn`", err=True)
                raise typer.Exit(1) from exc
    else:
        result = seat_calendar.seats(cycle, store, build_id=build, data_dir=settings.data_dir)
    for office, name in seat_calendar.OFFICE_NAMES.items():
        races = [race for race in result.races if race.office == office]
        if races:
            specials = sum(race.is_special for race in races)
            typer.echo(f"{name}: {len(races)} races ({specials} special)")
    typer.echo(f"wrote {result.key}")
    if result.unmatched is not None:
        _echo_unmatched(result.unmatched)


def _echo_unmatched(filings: list[seat_calendar.Filing]) -> None:
    for filing in filings:
        typer.echo(
            f"unmatched: {filing.candidate_id} {filing.office}"
            f" {filing.state}-{filing.district or '(blank)'}"
        )
    typer.echo(f"{len(filings)} unmatched filings recorded")


def _seats_state(state: states.State, cycle: int, build_id: str, *, report: bool) -> None:
    """`seats` for a state: its races by office, and with `report` its candidates in none."""
    _check_state_cycle(state, cycle)
    settings = get_settings()
    with psycopg.connect(settings.database_url) if report else nullcontext() as conn:
        try:
            result = state_transform.seats(
                state,
                cycle,
                R2.from_settings(settings),
                build_id=build_id,
                data_dir=settings.data_dir,
                sql_dir=settings.sql_dir,
                docs_dir=settings.dataset_docs_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
            )
        except FileNotFoundError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
    for office, (races, specials) in result.races.items():
        typer.echo(f"{office}: {races} races ({specials} special)")
    typer.echo(f"wrote {result.key}")
    if result.unmatched is not None:
        _echo_unmatched(result.unmatched)
        for office, count in Counter(filing.office for filing in result.unmatched).items():
            typer.echo(f"unmatched {office or '(no office)'}: {count}")


def _check_state_cycle(state: states.State, cycle: int) -> None:
    """A usage error unless `cycle` is an even year: a state's cycles are any its bronze holds."""
    try:
        paths.bronze_cycle_dir(cycle, state.code)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc


@app.command()
@step("transform")
def transform(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    build_id: Annotated[
        str | None,
        typer.Option(help="The build the silver partitions are for. Default: one starting now."),
    ] = None,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Build the cycle's silver tables from its bronze zips, check them, and upload them
    (spec §5.3). Run `fundlens seats --report` first: a check reads its unmatched filings.
    A state's are built by its own models, under the schema checks and its own."""
    if jurisdiction != paths.FEDERAL:
        _transform_state(states.STATES[jurisdiction], cycle, build_id or _new_build_id())
        return
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    settings = get_settings()
    with psycopg.connect(settings.database_url) as conn:
        try:
            result = runner.transform(
                cycle,
                R2.from_settings(settings),
                build_id=build_id or _new_build_id(),
                data_dir=settings.data_dir,
                sql_dir=settings.sql_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
            )
        except FileNotFoundError as exc:
            typer.echo(f"{exc}: run `fundlens extract --cycle {cycle}`", err=True)
            raise typer.Exit(1) from exc
    _echo_transformed(result)


def _transform_state(state: states.State, cycle: int, build_id: str) -> None:
    """`transform` for a state."""
    _check_state_cycle(state, cycle)
    settings = get_settings()
    try:
        result = state_transform.transform(
            state,
            cycle,
            R2.from_settings(settings),
            build_id=build_id,
            data_dir=settings.data_dir,
            sql_dir=settings.sql_dir,
            docs_dir=settings.dataset_docs_dir,
            limits=runner.Limits.from_settings(settings),
        )
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    _echo_transformed(result)


def _echo_transformed(result: runner.Transformed) -> None:
    for table, rows in result.row_counts.items():
        typer.echo(f"{table}: {rows} rows")
    for key in result.keys:
        typer.echo(f"wrote {key}")


@app.command()
# No family, like `extract`: `--full` is run by hand, and must not push the weekly monitor up.
@step("resolve")
def resolve(
    full: Annotated[
        bool,
        typer.Option("--full", help="Retrain the model and re-cluster every cycle's contributors."),
    ] = False,
    cycle: Annotated[
        int | None,
        typer.Option(
            help="Without --full: the cycle whose new contributor keys are resolved. Default: the"
            " current cycle, the next even year from today's."
        ),
    ] = None,
    build_id: Annotated[
        str | None,
        typer.Option(
            help="With --full: the model version the trained model is saved under. Each cycle's"
            " `resolved` marker goes under its newest transformed build. Default: a build"
            " starting now."
        ),
    ] = None,
    model_version: Annotated[
        str | None,
        typer.Option(
            "--model",
            help="With --full: resolve with the model saved as this version instead of training"
            " one, as that version: after a run that stopped once its model was saved. Excludes"
            " --build-id.",
        ),
    ] = None,
    trial: Annotated[
        bool,
        typer.Option(
            "--trial",
            help="With a state's --jurisdiction: write what each of its contributor keys would"
            " join to R2, and change nothing.",
        ),
    ] = False,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Resolve one cycle's new contributor keys against everything resolved before, with the
    live model and no training (spec §6.10, NEU-2062): each joins a donor or forms a new one, and
    no donor_id already given changes. The cycle's newest transformed build gets its donor_ids
    and its `resolved` marker.

    `--full` instead links every cycle's contributor keys into clusters of one person with
    Splink, saves the trained model, applies `resolution/overrides.yaml` and the confident
    adjudications of the configured model and prompt, gives each cluster its persistent
    donor_id, writes it onto each cycle's silver and writes each cycle's `resolved` marker (spec
    §6.3–§6.6). `--model` resolves with a saved model, trained by an earlier run, instead
    (NEU-2325).

    `--trial` links a state's keys of one cycle against a copy of the working file and writes what
    each would join to `resolution/trial/` in R2: the crosswalk, the working file and silver stay
    as they are (state foundation spec §8, ADR-0017). Without it, a state whose joins have passed
    their check is resolved as a federal cycle is, at the state threshold they passed at."""
    if trial and jurisdiction == paths.FEDERAL:
        raise typer.BadParameter("--trial needs a state's --jurisdiction", param_hint="--trial")
    if trial and full:
        raise typer.BadParameter("give --trial or --full, not both", param_hint="--trial")
    if jurisdiction != paths.FEDERAL:
        if full:
            # It trains on federal contributors, and a state's join the donors those make.
            raise typer.BadParameter("--full is for US only", param_hint="--full")
        if not trial and states.STATES[jurisdiction].join_threshold is None:
            raise typer.BadParameter(
                f"`resolve` runs for {jurisdiction} only with --trial until its joins pass their"
                " check",
                param_hint="--jurisdiction",
            )
    if full and cycle is not None:
        # `--full` resolves every cycle there is.
        raise typer.BadParameter("give --cycle or --full, not both", param_hint="--cycle")
    if not full:
        for given, name in ((build_id, "--build-id"), (model_version, "--model")):
            if given is not None:
                raise typer.BadParameter(f"{name} needs --full", param_hint=name)
        cycle = current_cycle(_today()) if cycle is None else cycle
        if trial:
            _resolve_trial(states.STATES[jurisdiction], cycle)
        else:
            _resolve_incremental(cycle, jurisdiction)
        return
    if model_version is not None and build_id is not None:
        # The run's version is the reused model's: there is no second one to name.
        raise typer.BadParameter("give --model or --build-id, not both", param_hint="--model")
    settings = get_settings()
    try:
        # Autocommit, so the crosswalk's `conn.transaction()` is a transaction of its own.
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            result = resolution.resolve_full(
                R2.from_settings(settings),
                build_id=model_version or build_id or _new_build_id(),
                reuse=model_version is not None,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                thresholds=resolution.Thresholds(
                    match=settings.resolve_match_threshold,
                    cluster=settings.resolve_cluster_threshold,
                ),
                max_keys=settings.resolve_max_cluster_keys,
                min_training_keys=settings.resolve_min_training_keys,
                em_max_pairs=settings.resolve_em_max_pairs,
                overrides_path=settings.overrides_path,
                adjudication=_adjudication(settings),
                adjudicate_min_amount=settings.adjudicate_min_amount,
                conn=conn,
                release=known_release(settings.otel_resource_attributes),
            )
    except (FileNotFoundError, overrides.OverridesError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    for cycle, build in result.builds.items():
        typer.echo(f"{cycle}: build {build}")
    typer.echo(f"{result.contributor_keys} contributor keys in {result.clusters} clusters")
    typer.echo(f"recluster: {result.reclustered.summary()}")
    overridden = result.overridden
    typer.echo(
        f"overrides: {overridden.merges} merges joining {overridden.clusters_joined} clusters"
        f" into others, {overridden.splits} splits"
    )
    typer.echo(f"adjudications: {result.adjudicated.summary()}")
    assigned = result.assigned
    typer.echo(
        f"crosswalk: {assigned.new_donors} new donors, {assigned.repointed} keys re-pointed,"
        f" {assigned.redirects} redirects"
    )
    done = "read" if result.parameters is resolution.Parameters.REUSED else "wrote"
    typer.echo(f"model {result.model_version}: {result.parameters}, {done} {result.model_key}")
    typer.echo(", ".join(f"{phase} {seconds:.2f} s" for phase, seconds in result.phase_s.items()))
    typer.echo(f"DuckDB memory limit: {result.memory_limit}")


def _check_state_threshold(name: str, threshold: float, settings: Settings) -> None:
    """Refuse a state threshold, called `name`, under the match threshold: no pair under that is
    kept, so it would change nothing."""
    if threshold < settings.resolve_match_threshold:
        raise typer.BadParameter(
            f"{name} must be at least the match threshold, {settings.resolve_match_threshold}"
        )


def _resolve_incremental(cycle: int, jurisdiction: str) -> None:
    """`resolve` without `--full`: `cycle`'s new keys, against the working file."""
    settings = get_settings()
    state_threshold: float | None = None
    if jurisdiction == paths.FEDERAL:
        try:
            seat_calendar.check_cycle(cycle)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    else:
        state = states.STATES[jurisdiction]
        _check_state_cycle(state, cycle)
        state_threshold = state.join_threshold
        # `resolve` has refused a state without one.
        assert state_threshold is not None
        _check_state_threshold(f"{jurisdiction}'s state threshold", state_threshold, settings)
    try:
        # Autocommit, so the crosswalk's `conn.transaction()` is a transaction of its own.
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            result = resolution.resolve_incremental(
                R2.from_settings(settings),
                cycle=cycle,
                jurisdiction=jurisdiction,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                thresholds=resolution.Thresholds(
                    match=settings.resolve_match_threshold,
                    # What joins two keys: for a state's, the state threshold in its place.
                    cluster=state_threshold or settings.resolve_cluster_threshold,
                ),
                max_keys=settings.resolve_max_cluster_keys,
                overrides_path=settings.overrides_path,
                adjudication=_adjudication(settings),
                adjudicate_min_amount=settings.adjudicate_min_amount,
                conn=conn,
                release=known_release(settings.otel_resource_attributes),
            )
    except (resolution.NoBaseline, FileNotFoundError, overrides.OverridesError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    of = f"{result.cycle}" if jurisdiction == paths.FEDERAL else f"{jurisdiction} {result.cycle}"
    typer.echo(f"{of}: build {result.build}")
    if state_threshold is not None:
        typer.echo(f"state threshold {state_threshold}")
    typer.echo(
        f"{result.new_keys} new contributor keys of {result.cycle_keys},"
        f" {result.returning_keys} returning to the working file,"
        f" {result.edges} pairs scored at or above the match threshold"
    )
    typer.echo(f"attach: {result.attached.summary()}")
    if jurisdiction != paths.FEDERAL:
        typer.echo(f"join guard: {result.refused} new keys refused a donor")
    overridden = result.overridden
    typer.echo(
        f"overrides: {overridden.merges} merges joining {overridden.clusters_joined} clusters"
        f" into others, {overridden.splits} splits"
    )
    typer.echo(f"adjudications: {result.adjudicated.summary()}")
    assigned = result.assigned
    typer.echo(
        f"crosswalk: {assigned.new_donors} new donors, {assigned.repointed} keys re-pointed,"
        f" {assigned.redirects} redirects"
    )
    if assigned.repointed:
        # Only an override or a verdict new since the last run re-points a key that stood, or a
        # returning key whose cluster no longer keeps its id (NEU-2465), and only this cycle's
        # silver is rewritten: the runbooks follow one with `resolve --full`.
        typer.echo(
            f"warning: {assigned.repointed} keys that stood were re-pointed by overrides,"
            " verdicts or returning keys; other cycles' silver and gold keep their old donor_ids"
            " until `fundlens resolve --full` and their reload",
            err=True,
        )
    typer.echo(f"model {result.model_version}: the live model, untrained")
    typer.echo(", ".join(f"{phase} {seconds:.2f} s" for phase, seconds in result.phase_s.items()))
    typer.echo(f"DuckDB memory limit: {result.memory_limit}")


def _resolve_trial(state: states.State, cycle: int) -> None:
    """`resolve --trial`: what `state`'s contributor keys of `cycle` would join. Prints counts
    only: the joins name people."""
    _check_state_cycle(state, cycle)
    settings = get_settings()
    threshold = (
        settings.resolve_state_threshold
        or state.join_threshold
        or settings.resolve_cluster_threshold
    )
    _check_state_threshold("RESOLVE_STATE_THRESHOLD", threshold, settings)
    try:
        # A read-only session: Postgres itself refuses a trial that would write.
        with psycopg.connect(
            settings.database_url, autocommit=True, options="-c default_transaction_read_only=on"
        ) as conn:
            result = resolution.resolve_trial(
                R2.from_settings(settings),
                jurisdiction=state.code,
                cycle=cycle,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                match_threshold=settings.resolve_match_threshold,
                state_threshold=threshold,
                max_keys=settings.resolve_max_cluster_keys,
                conn=conn,
                release=known_release(settings.otel_resource_attributes),
            )
    except (resolution.NoBaseline, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    record = result.record
    typer.echo(f"trial of {record.jurisdiction} {record.cycle}: build {record.build_id}")
    typer.echo(
        f"{record.keys} contributor keys: {record.exact} exact joins, {record.linked} linked,"
        f" {record.unjoined} joining no donor"
    )
    typer.echo(
        f"join guard: {record.refused_exact} exact and {record.refused_linked} linked joins"
        f" refused; {record.new_donors_refused} keys of new donors with several middle initials"
    )
    typer.echo(
        f"dollars: ${record.amount_exact:,} exact, ${record.amount_linked:,} linked,"
        f" ${record.amount_refused_exact:,} refused exact, ${record.amount_refused_linked:,}"
        f" refused linked, ${record.amount_unjoined:,} joining no donor"
    )
    typer.echo(
        f"{record.donors} donors joined; {record.linked_through_state_keys} keys linked only"
        f" through another of the state's; {record.near_misses} keys with a near miss"
    )
    typer.echo(
        f"model {record.model_version}: the live model, untrained; state threshold"
        f" {record.state_threshold}, match threshold {record.match_threshold}"
    )
    typer.echo(f"wrote {result.joins_key}")
    typer.echo(f"wrote {result.record_key}")
    typer.echo(", ".join(f"{phase} {seconds:.2f} s" for phase, seconds in result.phase_s.items()))
    typer.echo(
        f"{record.seconds:.2f} s, peak memory {record.peak_memory_gib:.2f} GiB"
        f" (DuckDB memory limit {result.memory_limit})"
    )


@app.command()
# No family, like `validate`: run by hand, to tune the cluster cap.
@step("recluster")
def recluster(
    max_keys: Annotated[
        int | None,
        typer.Option(help="The cluster cap. Default: RESOLVE_MAX_CLUSTER_KEYS.", min=2),
    ] = None,
    cluster_threshold: Annotated[
        float | None,
        typer.Option(
            help="Rebuild the components from the working file's edges at or above this"
            " probability first, leaving `component` alone. Default: linkage's components.",
            max=1.0,
        ),
    ] = None,
) -> None:
    """Rewrite the working file's clusters from its components under another cluster cap, then
    apply `resolution/overrides.yaml` and the confident adjudications, as `resolve --full` would;
    nothing else changes: no crosswalk, silver, marker or R2 (NEU-2122 §5.1).
    `--cluster-threshold` re-clusters components rebuilt at another threshold (NEU-2182)."""
    settings = get_settings()
    if cluster_threshold is not None and cluster_threshold < settings.resolve_match_threshold:
        # `edge` holds no pair under the match threshold: a lower one would need a re-predict.
        raise typer.BadParameter(
            f"must be at least the match threshold, {settings.resolve_match_threshold}",
            param_hint="--cluster-threshold",
        )
    try:
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            result = resolution.recluster_working_file(
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                max_keys=max_keys or settings.resolve_max_cluster_keys,
                cluster_threshold=cluster_threshold or settings.resolve_cluster_threshold,
                overrides_path=settings.overrides_path,
                adjudication=_adjudication(settings),
                adjudicate_min_amount=settings.adjudicate_min_amount,
                conn=conn,
                rebuild=cluster_threshold is not None,
            )
    except (FileNotFoundError, overrides.OverridesError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if cluster_threshold is not None:
        typer.echo(f"components rebuilt from the edges at or above {cluster_threshold}")
    typer.echo(f"recluster: {result.reclustered.summary()}")
    overridden = result.overridden
    typer.echo(
        f"overrides: {overridden.merges} merges joining {overridden.clusters_joined} clusters"
        f" into others, {overridden.splits} splits"
    )
    typer.echo(f"adjudications: {result.adjudicated.summary()}")
    typer.echo(f"{result.clusters} clusters")


def _adjudication(settings: Settings) -> adjudication.Version:
    """The verdicts `resolve` applies and `adjudicate` records: the model's and the prompt's."""
    return adjudication.Version(settings.adjudicate_model, settings.adjudicate_prompt_path.stem)


@app.command()
# No family, like `resolve`: run by hand between two resolves, and billed.
@step("adjudicate")
def adjudicate(
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="List the candidates; send nothing and write nothing."),
    ] = False,
    limit: Annotated[
        int | None,
        typer.Option(help="Ask about at most this many candidates, the most dollars first.", min=1),
    ] = None,
) -> None:
    """Ask the configured model about the ambiguous high-dollar clusters of the working file that
    it has no verdict on yet, and write its verdicts to app.adjudication (spec §6.8); the next
    `resolve --full` applies the confident ones."""
    settings = get_settings()
    prompt = adjudication.Prompt.load(settings.adjudicate_prompt_path)
    version = adjudication.Version(settings.adjudicate_model, prompt.version)
    client = None if dry_run else adjudication.client_for(settings)
    if not dry_run and client is None:
        typer.echo("DEEPINFRA_API_KEY is not set: nothing can be sent (try --dry-run)", err=True)
        raise typer.Exit(1)
    try:
        asserted = overrides.load(settings.overrides_path)
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            selected = adjudication.select(
                R2.from_settings(settings),
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
                version=version,
                min_amount=settings.adjudicate_min_amount,
                overrides=asserted,
                limit=limit,
            )
            typer.echo(
                f"candidates: {selected.clusters} clusters, {selected.pairs} pairs of at least"
                f" ${settings.adjudicate_min_amount}; {selected.already_decided} already decided"
                f" by {version.model} {version.prompt_version}"
            )
            typer.echo(f"chosen: {len(selected.chosen)}")
            if dry_run:
                for candidate in selected.chosen:
                    probability = (
                        "" if candidate.probability is None else f" p={candidate.probability:.3f}"
                    )
                    typer.echo(
                        f"{candidate.kind} {candidate.fingerprint[:12]} ${candidate.amount:.0f}"
                        f"{probability}: {len(candidate.a)} keys | {len(candidate.b)} keys,"
                        f" {candidate.a[0].contributor_key} | {candidate.b[0].contributor_key}"
                    )
                typer.echo("dry run: nothing sent, nothing written")
                return
            assert client is not None
            result = adjudication.adjudicate(
                selected.chosen,
                client=client,
                conn=conn,
                version=version,
                prompt=prompt,
                batch_size=settings.adjudicate_batch_size,
            )
    except (FileNotFoundError, overrides.OverridesError, adjudication.AdjudicationError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    for batch in result.batches:
        typer.echo(batch.summary())
    decisions = ", ".join(f"{n} {decision}" for decision, n in sorted(result.decisions.items()))
    typer.echo(f"recorded: {decisions or 'nothing'}")


def _figure(value: object | None) -> str:
    """A precision or recall as printed: four decimals, or `n/a` when it is undefined."""
    return "n/a" if value is None else f"{float(str(value)):.4f}"


@app.command()
# No family, like `resolve`: run by hand, once per DIME release and cycle.
@step("dime")
def dime(
    cycle: Annotated[int, typer.Option(help="The cycle the DIME file is for, by its even year.")],
    import_path: Annotated[
        Path,
        typer.Option(
            "--import", help="The downloaded DIME contribution file (contribDB_<cycle>.csv.gz)."
        ),
    ],
) -> None:
    """Archive a downloaded DIME contribution file in R2 and write the slim Parquet of its FEC
    individual rows that `fundlens validate` reads (ADR-0009)."""
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    settings = get_settings()
    try:
        result = validation.import_dime(
            R2.from_settings(settings),
            cycle=cycle,
            path=import_path,
            data_dir=settings.data_dir,
            limits=runner.Limits.from_settings(settings),
        )
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"rows read: {result.rows_read}")
    typer.echo(f"rows kept: {result.rows_kept}")
    typer.echo(f"distinct cids: {result.cids}")
    typer.echo(f"rows dropped (bad amount, date or cid): {result.rows_dropped}")
    typer.echo(f"wrote {result.parquet_key}")
    typer.echo(f"wrote {result.raw_key}")


@app.command()
# No family, like `resolve`: run by hand, and not a step `run` resumes.
@step("validate")
def validate(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    model_version: Annotated[
        str | None,
        typer.Option(help="The model the figures are recorded under. Default: the live model."),
    ] = None,
    top: Annotated[
        int, typer.Option(help="How many DIME donors, by matched dollars, the top scope scores.")
    ] = validation.DEFAULT_TOP,
    clusters: Annotated[
        bool,
        typer.Option(
            "--clusters",
            help="Score the working file's clusters instead of silver's donor_ids; write nothing.",
        ),
    ] = False,
    seed: Annotated[
        int | None,
        typer.Option(
            help="With a state's --jurisdiction: the seed its pairs are drawn by."
            f" Default: {join_check.DEFAULT_SEED}."
        ),
    ] = None,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Score the cycle's resolved donors against DIME: pairwise precision and recall, overall and
    over the top donors, written to app.resolution_quality and printed (ADR-0009).

    With a state's `--jurisdiction`, whose gifts DIME cannot score, check a labelled sample of its
    last trial's joins instead (state foundation spec §8, ADR-0017): two models label the pairs, a
    third settles what they do not agree on, and it exits 0 only when at least 95% of the joined
    pairs are one person."""
    if jurisdiction != paths.FEDERAL:
        for given, name in (
            (model_version is not None, "--model-version"),
            (top != validation.DEFAULT_TOP, "--top"),
            (clusters, "--clusters"),
        ):
            if given:
                raise typer.BadParameter(f"{name} is for US only", param_hint=name)
        _check_joins(
            states.STATES[jurisdiction],
            cycle,
            seed=join_check.DEFAULT_SEED if seed is None else seed,
        )
        return
    if seed is not None:
        raise typer.BadParameter("--seed needs a state's --jurisdiction", param_hint="--seed")
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    if top < 1:
        raise typer.BadParameter("must be at least 1", param_hint="--top")
    settings = get_settings()
    working_file = paths.resolution_database(settings.data_dir) if clusters else None
    try:
        with psycopg.connect(settings.database_url, autocommit=True) as conn:
            result = validation.validate(
                R2.from_settings(settings),
                cycle=cycle,
                model_version=model_version,
                top=top,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
                clusters=working_file,
            )
    except (FileNotFoundError, validation.NotResolved) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"{'scope':<8} {'precision':>9} {'recall':>9} {'keys':>10}"
        f" {'correct':>12} {'predicted':>12} {'true':>12}"
    )
    for scope, scored in (("overall", result.overall), (f"top {result.top_limit}", result.top)):
        typer.echo(
            f"{scope:<8} {_figure(scored.precision):>9} {_figure(scored.recall):>9}"
            f" {scored.labelled_keys:>10} {scored.correct_pairs:>12}"
            f" {scored.predicted_pairs:>12} {scored.true_pairs:>12}"
        )
    share = 100 * result.matched_rows / result.contribution_rows if result.contribution_rows else 0
    typer.echo(
        f"matched {result.matched_rows} of {result.contribution_rows} counted contributions"
        f" ({share:.1f}%)"
    )
    typer.echo(
        f"model {result.model_version}, DIME v{validation.DIME_VERSION}, build {result.build_id}"
    )
    if working_file is not None:
        typer.echo(f"clusters from {working_file}; nothing written")


def _check_joins(state: states.State, cycle: int, *, seed: int) -> None:
    """`validate` for a state: the join check. Prints counts only: its pairs name people."""
    hide_locals()
    _check_state_cycle(state, cycle)
    settings = get_settings()
    prompt = adjudication.Prompt.load(settings.adjudicate_prompt_path)
    try:
        # A read-only session, as the trial's: labels go to the bucket, never to `app`.
        with psycopg.connect(
            settings.database_url, autocommit=True, options="-c default_transaction_read_only=on"
        ) as conn:
            result = join_check.check(
                R2.from_settings(settings),
                jurisdiction=state.code,
                cycle=cycle,
                seed=seed,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
                client=adjudication.client_for(settings),
                versions=(
                    adjudication.Version(settings.join_check_first_model, prompt.version),
                    adjudication.Version(settings.join_check_second_model, prompt.version),
                    adjudication.Version(settings.join_check_third_model, prompt.version),
                ),
                prompt=prompt,
                batch_size=settings.adjudicate_batch_size,
            )
    except (join_check.CheckError, FileNotFoundError, adjudication.AdjudicationError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    _echo_sample(result)
    _echo_join_score(result.score)
    if not result.score.passed:
        raise typer.Exit(1)


def _labels(counts: Counter[join_check.Label]) -> str:
    return f"{counts['same']} same, {counts['different']} different, {counts['unsure']} unsure"


def _echo_sample(result: join_check.Checked) -> None:
    sample, trial = result.sample, result.sample.trial
    joined, near = sample.of("joined"), sample.of("near_miss")
    exact = sum(pair.outcome == "exact" for pair in joined)
    typer.echo(
        f"trial of {trial.jurisdiction} {trial.cycle}: build {trial.build_id}, model"
        f" {trial.model_version}, state threshold {trial.state_threshold}"
    )
    typer.echo(
        f"sample {sample.id}, seed {sample.seed}: {len(joined)} joined pairs ({exact} exact,"
        f" {len(joined) - exact} linked) of {sample.joined_keys} joined keys, {len(near)} near"
        f" misses of {sample.near_miss_keys}"
    )
    if sample.without_records:
        typer.echo(f"{sample.without_records} keys left out: their donor has no record to compare")
    typer.echo(f"{sample.left_out} keys left out: an earlier sample holds them")
    for role, labelled in zip(("first", "second", "third"), result.models, strict=True):
        asked = labelled.asked
        cost = "n/a" if asked.cost is None else f"${asked.cost:.4f}"
        typer.echo(
            f"{role} model {labelled.version.model} {labelled.version.prompt_version}:"
            f" {_labels(labelled.labels)}; {asked.requests} asked now, {asked.invalid} invalid"
            f" replies, cost {cost}"
        )
    typer.echo(
        f"the first two agreed on {result.agreed} of {len(sample.pairs)} pairs; the third settled"
        f" {len(sample.pairs) - result.agreed}"
    )


def _echo_join_score(score: join_check.JoinScore) -> None:
    low, high = score.interval
    typer.echo(f"joined: {_labels(score.joined)} (exact joins alone: {_labels(score.exact)})")
    typer.echo(
        f"near misses: {_labels(score.near_misses)}; {score.near_misses['same']} of"
        f" {score.near_misses.total()} were the same person"
    )
    typer.echo(
        f"precision {score.precision:.4f} of {score.joined.total()} joined pairs, 95% interval"
        f" {low:.4f} to {high:.4f}"
    )
    outcome = "passed" if score.passed else "failed"
    typer.echo(f"{outcome}: at least {join_check.PASS_PRECISION:.2f} is needed")


def _bands(title: str, bands: list[diagnosis.Band]) -> None:
    typer.echo(f"{title:<20} {'wrong':>12} {'correct':>12} {'precision':>9}")
    for band in bands:
        typer.echo(
            f"{band.label:<20} {band.wrong:>12} {band.correct:>12} {_figure(band.precision):>9}"
        )


@app.command()
# No family, like `validate`: run by hand, to find what the wrong pairs are.
@step("diagnose")
def diagnose(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    sample: Annotated[
        int,
        typer.Option(
            help=f"Also print this many wrong pairs from clusters of"
            f" {diagnosis.SAMPLE_MAX_KEYS} keys or fewer, to classify by hand.",
            min=0,
        ),
    ] = 0,
) -> None:
    """Take the working file's wrong pairs against DIME apart: by cluster size and dollars, direct
    or chained, field agreement and name commonness; write nothing (NEU-2182)."""
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    settings = get_settings()
    working_file = paths.resolution_database(settings.data_dir)
    try:
        result = diagnosis.diagnose(
            R2.from_settings(settings),
            cycle=cycle,
            data_dir=settings.data_dir,
            limits=runner.Limits.from_settings(settings),
            working_file=working_file,
            sample=sample,
        )
    except (FileNotFoundError, validation.NotResolved) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    found = result.breakdown
    precision = found.correct / found.predicted if found.predicted else None
    typer.echo(
        f"pairs: {found.predicted} predicted, {found.correct} correct, {found.wrong} wrong"
        f" (precision {_figure(precision)})"
    )
    _bands("cluster keys", found.by_size)
    _bands("cluster dollars", found.by_dollars)
    _bands("link", found.by_link)
    _bands("keys sharing name", found.by_name)
    typer.echo(
        " ".join(f"{field:<12}" for field in diagnosis.FIELDS) + f" {'wrong':>12} {'correct':>12}"
    )
    for pattern in found.patterns:
        typer.echo(
            " ".join(f"{level:<12}" for level in pattern.levels)
            + f" {pattern.wrong:>12} {pattern.correct:>12}"
        )
    for n, pair in enumerate(found.sample, start=1):
        typer.echo(f"sample {n}: cluster {pair.cluster_id} ({pair.keys} keys), {pair.link}")
        for side in (pair.a, pair.b):
            fields = " | ".join("" if value is None else value for value in side.fields)
            typer.echo(f"  {side.contributor_key} cid {side.bonica_cid}: {fields}")
    share = 100 * result.matched_rows / result.contribution_rows if result.contribution_rows else 0
    typer.echo(
        f"matched {result.matched_rows} of {result.contribution_rows} counted contributions"
        f" ({share:.1f}%), build {result.build_id}"
    )
    typer.echo(f"clusters from {working_file}; nothing written")


@app.command()
# No family, like `extract`: a hand backfill must not push the weekly monitor up.
@step("load")
def load(
    cycle: Annotated[int, typer.Option(help="The cycle, by its even year.")],
    build_id: Annotated[
        str | None,
        typer.Option(help="The transformed build to load. Default: the newest one."),
    ] = None,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Build the Postgres schema `gold_build` from the cycle's silver partitions, check it, and
    write the `loaded` marker (spec §5.5); `fundlens publish` swaps it in."""
    _load(cycle, build_id, jurisdiction)


def _load(
    cycle: int, build_id: str | None, jurisdiction: str, *, with_states: Collection[str] = ()
) -> None:
    """`load`, and in the weekly run each of `with_states` from its build of the same id."""
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    settings = get_settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        try:
            result = gold_load.load(
                cycle,
                R2.from_settings(settings),
                build_id=build_id,
                data_dir=settings.data_dir,
                sql_dir=settings.sql_dir,
                docs_dir=settings.dataset_docs_dir,
                limits=runner.Limits.from_settings(settings),
                conn=conn,
                jurisdiction=jurisdiction,
                with_states=with_states,
            )
        except FileNotFoundError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
    for table, rows in result.row_counts.items():
        typer.echo(f"{table}: {rows} rows")
    quality = result.quality
    if quality.validated:
        typer.echo(
            f"quality: precision {_figure(quality.precision)} recall {_figure(quality.recall)}"
            f" (top {_figure(quality.precision_top)}/{_figure(quality.recall_top)}),"
            f" {quality.matched_rows} matched rows, DIME v{quality.dime_version}"
        )
    else:
        typer.echo(f"quality: not validated for model {quality.model_version or '(none saved)'}")
    if quality.overrides_count is not None:
        typer.echo(
            f"resolution: release {quality.resolver_version or '(unknown)'},"
            f" {quality.overrides_count} overrides,"
            f" {quality.adjudications_applied} adjudications applied"
        )
    typer.echo(
        f"loaded build {result.build_id} into gold_build"
        f" (aggregates {result.aggregate_s:.2f} s, copy {result.copy_s:.2f} s)"
    )


@app.command()
@step("publish", family="publish")
def publish(
    cycle: Annotated[
        int | None, typer.Option(help="The cycle whose loaded build goes live.")
    ] = None,
    rollback: Annotated[
        bool,
        typer.Option("--rollback", help="Swap the previous build back in instead (no --cycle)."),
    ] = False,
    build_id: Annotated[
        str | None,
        typer.Option(help="Publish only this build: refuse if the loaded one is another."),
    ] = None,
    jurisdiction: Transforming = paths.FEDERAL,
) -> None:
    """Swap the loaded gold build in atomically, purge the Cloudflare zone, write the
    `published` marker and prune old silver builds, in R2 and on disk (spec §5.5). `--rollback`
    swaps the previous build back, downloading its silver first if the disk lacks it, and purges
    again."""
    if rollback and (cycle is not None or build_id is not None):
        raise typer.BadParameter("--rollback takes no --cycle or --build-id", param_hint="--cycle")
    if rollback and jurisdiction != paths.FEDERAL:
        # It swaps the whole of gold back, every jurisdiction's rows with it.
        raise typer.BadParameter("--rollback takes no --jurisdiction", param_hint="--jurisdiction")
    if not rollback and cycle is None:
        raise typer.BadParameter("--cycle is required", param_hint="--cycle")
    settings = get_settings()
    purge = cloudflare.purge_for(settings)
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        if rollback:
            try:
                rolled = gold_publish.rollback(
                    conn, R2.from_settings(settings), data_dir=settings.data_dir, purge=purge
                )
            except gold_publish.NothingToRollBack as exc:
                typer.echo(str(exc), err=True)
                raise typer.Exit(1) from exc
            typer.echo(f"rolled back: build {rolled.build_id} is live")
            typer.echo(f"build {rolled.previous_build_id} is now gold_prev")
            return
        assert cycle is not None
        try:
            seat_calendar.check_cycle(cycle)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
        try:
            result = gold_publish.publish(
                cycle,
                R2.from_settings(settings),
                conn=conn,
                data_dir=settings.data_dir,
                purge=purge,
                build_id=build_id,
                jurisdiction=jurisdiction,
            )
        except gold_publish.NothingToPublish as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
    swapped = "published" if result.swapped else "finished publishing"
    whose = "" if jurisdiction == paths.FEDERAL else f"{jurisdiction} "
    typer.echo(f"{swapped} build {result.build_id} of {whose}{cycle}")
    for state in result.states:
        typer.echo(f"{swapped} build {result.build_id} of {state} {cycle}")
    typer.echo(f"previous build: {result.previous_build_id or 'none'}")
    typer.echo(f"cloudflare purge: {'done' if result.purged else 'skipped (not configured)'}")
    typer.echo(f"wrote {result.crosswalk_key}")
    typer.echo(f"pruned {result.pruned.builds} silver builds ({result.pruned.objects} objects)")


def _difference(result: gold_compare.TableComparison, schema: str, against: str) -> str:
    """One table's line of `compare-gold`, after its name."""
    if result.only_in is not None:
        return f"only in {result.only_in}"
    if result.equal:
        report = "equal"
    else:
        report = (
            f"{result.schema_only} rows only in {schema}, {result.against_only} only in {against}"
        )
    skipped = [
        f"{', '.join(columns)}, only in {side}"
        for side, columns in ((schema, result.schema_columns), (against, result.against_columns))
        if columns
    ]
    return f"{report} (not compared: {'; '.join(skipped)})" if skipped else report


@app.command("compare-gold")
@step("compare-gold")
def compare_gold(
    schema: Annotated[str, typer.Option(help="The gold schema to compare.")] = "gold_build",
    against: Annotated[str, typer.Option(help="The gold schema to compare it with.")] = "gold",
) -> None:
    """Show that two gold schemas hold the same federal figures, table by table, by default the
    loaded `gold_build` and the live `gold` (state foundation spec §3.4). Exits 1 on any
    difference. Do not run it while a publish or a rollback might."""
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        try:
            results = gold_compare.compare(conn, schema, against)
        except gold_compare.NoTables as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
    for result in results:
        typer.echo(f"{result.table}: {_difference(result, schema, against)}")
    if not all(result.equal for result in results):
        raise typer.Exit(1)


def _today() -> date:
    return datetime.now(UTC).date()


def _snapshot() -> None:
    """Publish the dataset's documentation and take today's dataset snapshot of the live build
    (spec §9), and say what was done; exit 1 when there is no live build, the documentation is
    not all there or the build is not ready to snapshot."""
    settings = get_settings()
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        try:
            result = dataset_publish.snapshot(
                conn,
                R2.from_settings(settings),
                R2.from_settings(settings, bucket=settings.r2_public_bucket),
                snapshot_date=_today(),
                data_dir=settings.data_dir,
                overrides_path=settings.overrides_path,
                docs_dir=settings.dataset_docs_dir,
                workers=settings.dataset_copy_workers,
            )
        except (
            dataset_publish.NothingPublished,
            dataset_publish.DocsMissing,
            dataset_publish.BuildNotReady,
        ) as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
    docs = ", ".join(key.removeprefix(paths.DATASET_PREFIX) for key in result.docs_put)
    typer.echo(f"docs: {f'put {docs}' if docs else 'unchanged'}")
    taken = "took" if result.created else "already took"
    typer.echo(f"{taken} snapshot {result.snapshot_date} of build {result.build_id}")
    typer.echo(f"latest/: {'copied' if result.latest_copied else 'already the newest'}")
    removed = ", ".join(str(removed_date) for removed_date in result.removed) or "none"
    typer.echo(f"removed snapshots: {removed}")


@app.command()
def dataset(
    snapshot: Annotated[
        bool,
        typer.Option("--snapshot", help="Publish today's snapshot of the live build."),
    ] = False,
) -> None:
    """Publish the live build to the public bucket as today's dataset snapshot, make `latest/`
    a copy of it and keep the newest 8 (spec §9). Running it again the same day does nothing."""
    # Ahead of `reporting`: a usage error is not a crash.
    if not snapshot:
        raise typer.BadParameter("--snapshot is required", param_hint="--snapshot")
    # No family: the weekly monitor is `run`'s, which takes the snapshot with `--dataset`.
    with reporting("dataset", None):
        _snapshot()


@dataclass
class _StateBuilds:
    """The states of one scheduled run (state foundation spec §3.5): each built up to the load
    inside a failure boundary of its own, under the run's build id, and reported to its own monitor.

    Only a state with a live build is built. A state's first build is compared and published by
    hand, and one taken out of production by hand stays out.
    """

    cycle: int
    build_id: str
    from_stage: pipeline.Stage | None = None
    failed: set[str] = field(default_factory=set[str])

    def build(self) -> list[str]:
        """Build every live state; the codes of those to load. A state's crash goes no further
        than its monitor, Bugsink and the output: the load then reads its live build."""
        store = R2.from_settings(get_settings())
        live = markers.read_all_live(store)
        built: list[str] = []
        for code, state in sorted(states.STATES.items()):
            if state.extract is None or state.register is None:
                continue
            if code not in live:
                typer.echo(f"{code}: not live, so not built")
                continue
            typer.echo(f"{code}: build {self.build_id} of {self.cycle}")
            with sentry_sdk.isolation_scope() as scope:
                scope.set_tag("jurisdiction", code)
                try:
                    pipeline.run(
                        self.cycle,
                        store,
                        build_id=self.build_id,
                        steps=self._steps(state),
                        from_stage=self.from_stage,
                        jurisdiction=code,
                    )
                    # Not a stage: it has no marker, and a resume that skips the resolve needs it.
                    if state.join_threshold is not None:
                        self._restamp(code, store)
                except Exception as exc:
                    self._fail(state, exc)
                else:
                    built.append(code)
            # Built or not: the load reads its live builds either way.
            resolution.put_back_live(store, jurisdiction=code, data_dir=get_settings().data_dir)
        return built

    def _steps(self, state: states.State) -> dict[pipeline.Stage, Callable[[], None]]:
        """A state's stages before the load. Its donors are resolved once its joins have passed
        their check (spec §8), against what the federal resolve before them left."""
        cycle, build_id, code = self.cycle, self.build_id, state.code

        def extract_stage() -> None:
            with reporting("extract", None):
                _extract_state(state, cycle, build_id)

        def transform_stage() -> None:
            # Its races first, as the federal ones are.
            seats(cycle=cycle, report=True, build_id=build_id, jurisdiction=code)
            transform(cycle=cycle, build_id=build_id, jurisdiction=code)

        steps: dict[pipeline.Stage, Callable[[], None]] = {
            "extract": extract_stage,
            "transform": transform_stage,
        }
        if state.join_threshold is not None:
            steps["resolve"] = lambda: resolve(cycle=cycle, jurisdiction=code)
        return steps

    def _restamp(self, code: str, store: R2) -> None:
        """Stamp the state's other live cycles again: this resolve, or the federal one before it,
        may have changed which donors pass the join guard (NEU-3451)."""
        settings = get_settings()
        with reporting("restamp", None):
            for each in resolution.restamp_live(
                store,
                jurisdiction=code,
                but=self.cycle,
                data_dir=settings.data_dir,
                limits=runner.Limits.from_settings(settings),
            ):
                typer.echo(
                    f"{code} {each.cycle}: restamped build {each.build_id}, {each.changed} of"
                    f" {each.contributions} contributions changed donor"
                )

    def fail_load(self, built: Collection[str], exc: Exception) -> None:
        """Report the states whose new builds the shared load failed with and passed without."""
        for code in built:
            self._fail(states.STATES[code], exc, "the load failed with its new build: ")

    def _fail(self, state: states.State, exc: Exception, where: str = "") -> None:
        # A step that stops on a missing input exits with the reason as its cause, and tells
        # Bugsink nothing. One that crashed has reported it, and the SDK drops the repeat.
        why = exc.__cause__ if isinstance(exc, typer.Exit) and exc.__cause__ else exc
        log.error("%s of the weekly run failed", state.name, exc_info=why)
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("jurisdiction", state.code)
            sentry_sdk.capture_exception(why)
        sentry_sdk.flush()
        self.failed.add(state.code)
        summary = where + _exception_summary(why)
        typer.echo(f"{state.code}: failed, so its live build stays: {summary}", err=True)
        self._monitor(state).fail(f"{state.code}: {summary}")

    def report_published(self) -> None:
        """Push each state's monitor whose build this run, or the run it resumes, has published:
        up, or down where its source did not give all it should. No other state's is pushed."""
        store = R2.from_settings(get_settings())
        for code, state in sorted(states.STATES.items()):
            if code in self.failed or not markers.exists(
                "published", store, cycle=self.cycle, build_id=self.build_id, jurisdiction=code
            ):
                continue
            published = f"{code}: published build {self.build_id} of {self.cycle}"
            # From the marker, so that a resume, which skips a finished extract, says it too.
            extracted = markers.read(
                "extracted", store, cycle=self.cycle, build_id=self.build_id, jurisdiction=code
            )
            if extracted is not None and extracted.not_kept:
                missed = extracted.not_kept
                self._monitor(state).fail(
                    f"{published}, but {len(missed)} responses not kept: {', '.join(missed)}"
                )
            else:
                self._monitor(state).ok(published)

    def _monitor(self, state: states.State) -> Heartbeat:
        return heartbeat_for(state.monitor, get_settings())


def _stages(
    cycle: int,
    build_id: str,
    *,
    scheduled: bool = False,
    yes: bool = False,
    state_builds: _StateBuilds | None = None,
) -> dict[pipeline.Stage, Callable[[], None]]:
    """Each stage of `run` as the commands it is, each under its own `step` wrapper: a crash
    reaches Bugsink tagged with the step that crashed, and `publish` pushes its own monitor.
    With `state_builds`, the load stage builds the states first, and loads what they built; a load
    that fails with those builds is run again without them."""

    def transform_stage() -> None:
        # The seat calendar first: a transform check reads the unmatched filings it records.
        seats(cycle=cycle, report=True, build_id=build_id)
        transform(cycle=cycle, build_id=build_id)

    def resolve_stage() -> None:
        # The cycle's new keys, against the live model and the working file (spec §6.10).
        settings = get_settings()
        if resolution.incremental_ready(R2.from_settings(settings), settings.data_dir):
            resolve(cycle=cycle)
        elif scheduled and not yes:
            # Hours of training and every cycle re-clustered: never unattended (NEU-2062).
            typer.echo(
                "no live model and working file to resolve against, and a scheduled run does"
                " not start `resolve --full` by itself: run it by hand, or pass --yes",
                err=True,
            )
            raise typer.Exit(1)
        else:
            # Every cycle's, training the model under this build: nothing resolved yet.
            resolve(full=True, build_id=build_id)

    def extract_stage() -> None:
        # The archive first: the `extracted` marker is the bulk files' extract's last write, so a
        # failed archive leaves the step to run again on a resume.
        extract_archive(since=None, until=None)
        extract(cycle=cycle, file=None, build_id=build_id)

    def load_stage() -> None:
        # Outside `load`'s reporting: a state's failure is not the load's.
        broke: Exception | None = None
        built = state_builds.build() if state_builds is not None else []
        if built:
            try:
                with tracer.start_as_current_span("fundlens load"):
                    _load(cycle, build_id, paths.FEDERAL, with_states=built)
                return
            except Exception as exc:
                broke = exc
                typer.echo(
                    f"load: failed with the new builds of {', '.join(built)}, so again with their"
                    f" live ones: {_exception_summary(exc)}",
                    err=True,
                )
        with reporting("load", None):
            _load(cycle, build_id, paths.FEDERAL)
        # Only now is it known to be the states' failure, and not the load's own.
        if state_builds is not None and broke is not None:
            state_builds.fail_load(built, broke)

    return {
        "extract": extract_stage,
        "transform": transform_stage,
        "resolve": resolve_stage,
        "load": load_stage,
        # Told the build, so it refuses to swap in one another hand loaded since.
        "publish": lambda: publish(cycle=cycle, rollback=False, build_id=build_id),
    }


@app.command()
def run(
    cycle: Annotated[
        int | None,
        typer.Option(
            help="The cycle, by its even year. Default: the current cycle, the next even year"
            " from today's."
        ),
    ] = None,
    dataset: Annotated[
        bool,
        typer.Option(
            "--dataset",
            help="Then publish today's dataset snapshot of the live build (`dataset --snapshot`).",
        ),
    ] = False,
    build_id: Annotated[
        str | None,
        typer.Option(
            help="Resume this build: its steps with a marker are skipped. Default: a new build"
            " starting now."
        ),
    ] = None,
    from_stage: Annotated[
        pipeline.Stage | None,
        typer.Option("--from", help="Run this step and every one after it, markers or not."),
    ] = None,
    scheduled: Annotated[
        bool,
        typer.Option(
            "--scheduled",
            help="Push the `fundlens/weekly` monitor, and build each live state too. Passed only"
            " by the Prefect deployment and by a hand resume of a failed Sunday build.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="With --scheduled: resolve with `--full` when there is nothing to resolve"
            " incrementally against, rather than stop.",
        ),
    ] = False,
    jurisdiction: FederalOnly = paths.FEDERAL,
) -> None:
    """Run extract, transform, resolve, load and publish for one build of one cycle, skipping
    each step whose marker exists for the build (spec §5.1, §5.6).

    Resolve is incremental: the cycle's new contributor keys, against the live model (spec
    §6.10). With no live model or working file it is `resolve --full`, except in a scheduled
    run, which stops there unless given `--yes` (NEU-2062).

    With `--scheduled`, each state with a live build is then built too, under the same build id,
    and goes into the same load and publish (state foundation spec §3.5). A state that fails keeps
    its live build, is reported to Bugsink and its own monitor, and changes no exit code.

    Exit codes: 0 when every step finished, now or in an earlier run of the build; 1 when a step
    crashed (reported to Bugsink, tagged with the step) or stopped on an input it names as
    missing, a build a newer one has superseded, or a scheduled run's full resolve; 2 on a usage
    error (a cycle with no seat calendar, a malformed --build-id), which runs nothing and reports
    nothing.
    """
    # Ahead of `reporting`: a usage error is not a crash, so it neither reaches Bugsink nor
    # pushes the weekly monitor down.
    if yes and not scheduled:
        # A run by hand resolves in full by itself when it must.
        raise typer.BadParameter("--yes needs --scheduled", param_hint="--yes")
    cycle = current_cycle(_today()) if cycle is None else cycle
    try:
        seat_calendar.check_cycle(cycle)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--cycle") from exc
    if build_id is None:
        build_id = _new_build_id()
    else:
        try:
            paths.parse_build_id(build_id)
        except ValueError as exc:
            raise typer.BadParameter(str(exc), param_hint="--build-id") from exc
    # Only with `--scheduled` does a run push `fundlens/weekly`: the backfill's hand runs,
    # reruns and resumes must neither reset its deadman nor alert as a failed Sunday.
    with reporting("run", "weekly" if scheduled else None):
        typer.echo(f"build {build_id} of {cycle}")
        state_builds = _StateBuilds(cycle, build_id, from_stage) if scheduled else None
        stages = _stages(cycle, build_id, scheduled=scheduled, yes=yes, state_builds=state_builds)
        try:
            ran = pipeline.run(
                cycle,
                R2.from_settings(get_settings()),
                build_id=build_id,
                steps=stages,
                from_stage=from_stage,
            )
        except pipeline.SupersededBuild as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(1) from exc
        for stage in ran.skipped:
            typer.echo(f"{stage}: skipped, done already")
        typer.echo(f"finished build {build_id} of {cycle}: ran {', '.join(ran.ran) or 'nothing'}")
        if state_builds is not None:
            state_builds.report_published()
        if dataset:
            # After the `published` marker. A resumed run takes it too: a no-op once taken.
            with reporting("dataset", None):
                _snapshot()


@app.command("crash-test", hidden=True)
@step("crash-test", family="weekly")
def crash_test(
    recover: Annotated[
        bool, typer.Option("--recover", help="Succeed instead, pushing the monitor back up.")
    ] = False,
) -> None:
    """Crash on purpose, to prove a step's crash reaches Bugsink and the `fundlens/weekly`
    monitor (docs/runbooks/coolify-setup.md)."""
    if not recover:
        raise RuntimeError("deliberate crash from `fundlens crash-test`")
