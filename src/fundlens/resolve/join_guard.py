"""The join guard (CONTEXT.md; state foundation spec §8, ADR-0017, NEU-3450): the rule a state's
contributor key must pass before its gifts carry a donor's id.

Most of the joins that Massachusetts' join check called two people went to donors whose keys hold
more than one middle initial: probably several people merged into one, to whom even an exact key is
a wrong join. So:

1. a donor's keys, with the ones joining it, hold at most one distinct middle initial;
2. a key the crosswalk does not hold joins only a donor that already has a key of its first name,
   last name and ZIP5.

A key that fails is refused: its gifts in that state carry no donor_id. The guard never changes a
donor or a federal gift, and never gives a key a second donor.

It is applied twice. `refuse` tests the keys linked this run, after `cluster.attach` and before
the crosswalk gives them ids; `single_initial` finds the donors whose gifts may carry an id when
`crosswalk.onto_silver` stamps a state's silver, which is what refuses an exact key. A trial
(`runner.resolve_trial`) applies both, so what the join check samples is what a real run writes.

A contributor key is `LAST, FIRST MIDDLE|ZIP5|EMPLOYER|OCCUPATION` (`normalize.contributor_key`),
and the working file keeps no middle name, so the parts are read from the key. A first name of two
words reads as a first and a middle name, which errs toward refusing.
"""

import duckdb

from fundlens.resolve.cluster import CLUSTER_TABLE

# The new keys `refuse` refused: a temp table of `contributor_key`.
REFUSED_TABLE = "refused_key"


def _given_names(key: str) -> str:
    # Empty for a name with no comma: `split_part` gives '' past the last part.
    return f"split_part(split_part({key}, '|', 1), ', ', 2)"


def first_name(key: str) -> str:
    """SQL for the first name in the contributor key `key`, an SQL expression; NULL if none."""
    return f"nullif(split_part({_given_names(key)}, ' ', 1), '')"


def middle_initial(key: str) -> str:
    """SQL for the first letter of the word after the first name in `key`; NULL if none."""
    return f"nullif(left(split_part({_given_names(key)}, ' ', 2), 1), '')"


def last_name(key: str) -> str:
    """SQL for the last name in `key`, which is the whole name when it has no comma."""
    return f"nullif(split_part(split_part({key}, '|', 1), ', ', 1), '')"


def zip5(key: str) -> str:
    """SQL for the ZIP5 in `key`; NULL if none."""
    return f"nullif(split_part({key}, '|', 2), '')"


def single_initial(keys: str, *, by: str) -> str:
    """The query for each `by` of the relation `keys`, which has a `contributor_key`, whose keys
    together hold at most one distinct middle initial."""
    initial = middle_initial("contributor_key")
    # NULLs are not counted, and the two are both NULL when no key has an initial.
    return (
        f"SELECT {by} FROM {keys} GROUP BY {by}"
        f" HAVING min({initial}) IS NOT DISTINCT FROM max({initial})"
    )


def refuse(con: duckdb.DuckDBPyConnection, *, new_keys: str, standing: str) -> int:
    """The new keys the guard refuses, as the temp table `refused_key`; how many.

    `con` holds `cluster` as `attach` leaves it, the table `new_keys` of the keys it placed, and
    `standing`, the crosswalk before this run. A key of `new_keys` that `standing` holds is a
    returning one: it is not tested, and counts as standing. Of each cluster holding standing keys:

    - if those and all the new keys placed with them hold more than one middle initial, every new
      key is refused, not the odd one out: two new keys with different initials would each pass
      alone, and together leave the donor with two;
    - else a new key is refused when no standing key has its first name, last name and ZIP5. Each
      is tested by itself, whatever pair or other new key joined it.

    A cluster of new keys alone joins no donor, so none of its keys is tested here."""
    agree = " AND ".join(
        f"{part('s.contributor_key')} = {part('f.contributor_key')}"
        for part in (first_name, last_name, zip5)
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE {REFUSED_TABLE} AS
        WITH
            fresh AS (
                SELECT c.cluster_id, c.contributor_key
                FROM {CLUSTER_TABLE} AS c
                SEMI JOIN {new_keys} USING (contributor_key)
                ANTI JOIN {standing} USING (contributor_key)
            ),
            stood AS (
                SELECT c.cluster_id, c.contributor_key
                FROM {CLUSTER_TABLE} AS c
                SEMI JOIN {standing} USING (contributor_key)
                WHERE c.cluster_id IN (SELECT cluster_id FROM fresh)
            ),
            clean AS ({single_initial("(FROM fresh UNION ALL FROM stood)", by="cluster_id")}),
            agreeing AS (
                SELECT DISTINCT f.contributor_key
                FROM fresh AS f JOIN stood AS s ON s.cluster_id = f.cluster_id AND {agree}
            )
        SELECT contributor_key FROM fresh
        WHERE cluster_id IN (SELECT cluster_id FROM stood)
            AND (
                cluster_id NOT IN (SELECT cluster_id FROM clean)
                OR contributor_key NOT IN (SELECT contributor_key FROM agreeing)
            )
        """
    )
    [(refused,)] = con.execute(f"SELECT count(*) FROM {REFUSED_TABLE}").fetchall()
    return refused
