"""`GET /v1/payee-lookup?q=`: payee keys with no page, found by name, each with every committee
that paid it in each cycle (every-FEC-dollar spec §5.4, §5.5; ADR-0013).

`/v1/search` lists only what has a page. A person paid by committees, and a name that names
nobody, have none, so they are looked up here in `gold.payee_lookup` instead. The match is
`/v1/search`'s: pg_trgm word similarity, `<%` its indexed form (`gin_trgm_ops`), so
`avery morrison` finds `MORRISON AVERY`. Up to `LIMIT` keys, best match first, then the most
money; ties by key, so a page of results is stable.

Each key carries at most `GROUP_CAP` groups, newest cycle first, then most first. 100, because
no 2024 key has more than 25 (measured on build `20261130T093124Z`, spec §5.5), so the cap leaves
room for a key paid in several cycles while bounding a key no measurement foresaw. `group_count`
says how many it had before the cap.

The response sends `X-Robots-Tag: noindex`: it names people, so search engines are asked not to
index it, as the `/search` page that shows it (NEU-2677).
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response
from psycopg import Connection
from psycopg.rows import TupleRow, dict_row

from fundlens.api.deps import Conn
from fundlens.api.schemas import PayeeLookupGroup, PayeeLookupResult, problem_responses

router = APIRouter(prefix="/v1")

LIMIT = 20
GROUP_CAP = 100
ROBOTS = "noindex"

GROUP_FIELDS = tuple(PayeeLookupGroup.model_fields)

# The `limit` best-matching keys for `q`, and up to `groups` of each key's groups, a row per
# group, in the response's order.
QUERY = (
    "WITH matched AS ("
    " SELECT payee_key, word_similarity(%(q)s, payee_key) AS score,"
    " sum(amount) AS total, count(*) AS group_count"
    " FROM gold.payee_lookup WHERE %(q)s <%% payee_key"
    " GROUP BY payee_key"
    " ORDER BY score DESC, total DESC, payee_key"
    " LIMIT %(limit)s"
    "), ranked AS ("
    " SELECT lookup.*, row_number() OVER ("
    " PARTITION BY lookup.payee_key"
    " ORDER BY lookup.cycle DESC, lookup.amount DESC, lookup.committee_id) AS n"
    " FROM gold.payee_lookup AS lookup JOIN matched USING (payee_key)"
    ")"
    " SELECT matched.payee_key, matched.score, matched.total, matched.group_count,"
    " ranked.cycle, ranked.committee_id, committee.name AS committee_name,"
    " ranked.candidate_id, ranked.name, ranked.city, ranked.state,"
    " ranked.amount, ranked.payment_count"
    " FROM matched JOIN ranked USING (payee_key)"
    " LEFT JOIN gold.committee USING (committee_id)"
    " WHERE ranked.n <= %(groups)s"
    " ORDER BY matched.score DESC, matched.total DESC, matched.payee_key, ranked.n"
)


def look_up(
    conn: Connection[TupleRow], q: str, *, limit: int = LIMIT, groups: int = GROUP_CAP
) -> list[PayeeLookupResult]:
    """The `limit` keys best matching `q`, each with up to `groups` of its groups."""
    results: dict[str, PayeeLookupResult] = {}
    for row in conn.cursor(row_factory=dict_row).execute(
        QUERY, {"q": q, "limit": limit, "groups": groups}
    ):
        result = results.get(row["payee_key"])
        if result is None:
            result = results[row["payee_key"]] = PayeeLookupResult(
                payee_key=row["payee_key"],
                score=row["score"],
                total=row["total"],
                group_count=row["group_count"],
                groups=[],
            )
        result.groups.append(PayeeLookupGroup(**{field: row[field] for field in GROUP_FIELDS}))
    return list(results.values())


@router.get("/payee-lookup", responses=problem_responses(422, 503))
def payee_lookup(
    conn: Conn,
    response: Response,
    q: Annotated[str, Query(min_length=2, max_length=100)],
) -> list[PayeeLookupResult]:
    response.headers["X-Robots-Tag"] = ROBOTS
    return look_up(conn, q)
