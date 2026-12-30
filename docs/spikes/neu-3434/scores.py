"""Steps 2 and 3: how many distinct scores the offending components' joining edges carry, and if
a same-name edge ever shares one with another edge, which `same_name_first` turns on."""

import shared

# isort: split
from common import connect, show, start


def main() -> None:
    start()
    with connect() as con:
        con.execute("SET memory_limit = '2GB'")
        shared.attach_small(con)
        [(scores, edges, same, mixed)] = con.execute(
            """
            WITH
                named AS (
                    SELECT
                        e.match_probability AS score,
                        coalesce(l.first_name = r.first_name, false) AS same
                    FROM edge AS e
                    JOIN contributor AS l ON l.contributor_key = e.contributor_key_l
                    JOIN contributor AS r ON r.contributor_key = e.contributor_key_r
                ),
                score AS (
                    SELECT count(*) AS n, count(*) FILTER (same) AS same FROM named GROUP BY score
                )
            SELECT count(*), sum(n), sum(same), count(*) FILTER (same > 0 AND same < n) FROM score
            """
        ).fetchall()
    show(
        "joining edges",
        {"edges": edges, "scores": scores, "same_name_edges": same, "scores_of_both_kinds": mixed},
    )


if __name__ == "__main__":
    main()
