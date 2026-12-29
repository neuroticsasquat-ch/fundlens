"""Request dependencies: what a route is handed instead of reaching into `app.state`."""

from collections.abc import Callable, Collection, Iterator
from typing import Annotated

from fastapi import Depends, Request
from psycopg import Connection
from psycopg.rows import TupleRow

from fundlens import paths
from fundlens.api.dataset import DatasetIndex
from fundlens.api.itemized import PAGE_SIZE, ItemizedReader
from fundlens.load.db import Pool
from fundlens.settings import Settings


def get_pool(request: Request) -> Pool:
    return request.app.state.pool


def get_conn(request: Request) -> Iterator[Connection[TupleRow]]:
    """A pooled connection for the length of the request."""
    with get_pool(request).connection() as conn:
        yield conn


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_itemized(request: Request) -> ItemizedReader:
    return request.app.state.itemized


def get_itemized_of(
    request: Request, federal: Annotated[ItemizedReader, Depends(get_itemized)]
) -> Callable[[str], ItemizedReader]:
    """The itemized reader of a jurisdiction: a candidate's or committee's own, by its row."""

    def of(jurisdiction: str) -> ItemizedReader:
        if jurisdiction == paths.FEDERAL:
            return federal
        return request.app.state.state_itemized[jurisdiction]

    return of


def get_state_itemized(request: Request) -> Collection[ItemizedReader]:
    """Each state's itemized reader, for what a donor gave in every jurisdiction."""
    return request.app.state.state_itemized.values()


def get_dataset(request: Request) -> DatasetIndex:
    return request.app.state.dataset


def get_page_size() -> int:
    """Rows per `/contributions` page; a dependency so a test can page a small fixture."""
    return PAGE_SIZE


PoolDep = Annotated[Pool, Depends(get_pool)]
Conn = Annotated[Connection[TupleRow], Depends(get_conn)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
Itemized = Annotated[ItemizedReader, Depends(get_itemized)]
ItemizedOf = Annotated[Callable[[str], ItemizedReader], Depends(get_itemized_of)]
StateItemized = Annotated[Collection[ItemizedReader], Depends(get_state_itemized)]
DatasetDep = Annotated[DatasetIndex, Depends(get_dataset)]
PageSize = Annotated[int, Depends(get_page_size)]
