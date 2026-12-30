"""The join guard's parts (state foundation spec §8, ADR-0017, NEU-3450) on hand-made keys and
clusters. A trial and a real run under it are in `tests/integration/test_join_guard.py`."""

import duckdb
import pytest

from fundlens.resolve import join_guard


@pytest.mark.parametrize(
    ("key", "first", "initial", "last", "zip5"),
    [
        ("SMITH, JOHN BRUCE|02138|ACME|CLERK", "JOHN", "B", "SMITH", "02138"),
        ("SMITH, JOHN B|02138||", "JOHN", "B", "SMITH", "02138"),
        # One given word, so no middle initial, and no ZIP5.
        ("SMITH, JOHN||ACME|", "JOHN", None, "SMITH", None),
        # Only the first middle word counts.
        ("VAN DYKE, JOHN BRUCE CARL|02138||", "JOHN", "B", "VAN DYKE", "02138"),
        # A first name of two words reads as a first and a middle name.
        ("SMITH, MARY ANN|02138||", "MARY", "A", "SMITH", "02138"),
        # No comma, so no given names, whatever the words after the first.
        ("SMITH JOHN BRUCE|02138||", None, None, "SMITH JOHN BRUCE", "02138"),
        ("|||", None, None, None, None),
    ],
)
def test_the_parts_of_a_contributor_key(
    key: str, first: str | None, initial: str | None, last: str | None, zip5: str | None
) -> None:
    parts = (join_guard.first_name, join_guard.middle_initial, join_guard.last_name)
    query = ", ".join(part("$key::VARCHAR") for part in (*parts, join_guard.zip5))

    assert duckdb.execute(f"SELECT {query}", {"key": key}).fetchall() == [
        (first, initial, last, zip5)
    ]


def test_a_donor_of_one_initial_or_none_has_a_single_initial() -> None:
    with duckdb.connect() as con:
        con.execute(
            """
            CREATE TABLE crosswalk AS FROM (VALUES
                (1, 'SMITH, JOHN|02138||'), (1, 'SMITH, JOHN B|02138||'),
                (1, 'SMITH, JOHN BRUCE|02139||'),
                (2, 'DOE, JAN|02138||'), (2, 'DOE|02138||'),
                (3, 'ROE, ANN C|02138||'), (3, 'ROE, ANN|02138||'), (3, 'ROE, ANN D|02138||')
            ) AS held (donor_id, contributor_key)
            """
        )
        query = join_guard.single_initial("crosswalk", by="donor_id")
        assert sorted(con.execute(query).fetchall()) == [(1,), (2,)]


# Each key's cluster, those the crosswalk held before the run, and those the run placed.
FED = "SMITH, JOHN|02138|ACME|"
FED_B = "SMITH, JOHN B|02139|ACME|"


@pytest.mark.parametrize(
    ("standing", "new", "refused"),
    [
        pytest.param([FED], {"SMITH, JOHN|02138|ZENITH|"}, set[str](), id="agrees"),
        pytest.param([FED], {"SMITH, JOHN B|02138||"}, set[str](), id="brings the one initial"),
        pytest.param(
            [FED, FED_B], {"SMITH, JOHN C|02138||"}, {"SMITH, JOHN C|02138||"}, id="a second one"
        ),
        # Any standing key will do, and the ZIP5 must be that same key's.
        pytest.param([FED, FED_B], {"SMITH, JOHN|02139||"}, set[str](), id="agrees with another"),
        pytest.param([FED], {"SMITH, JOHN|02140||"}, {"SMITH, JOHN|02140||"}, id="ZIP5"),
        pytest.param([FED], {"SMITH, JACK|02138||"}, {"SMITH, JACK|02138||"}, id="first name"),
        pytest.param([FED], {"SMYTH, JOHN|02138||"}, {"SMYTH, JOHN|02138||"}, id="last name"),
        # What neither has is not agreement.
        pytest.param(["SMITH, JOHN|||"], {"SMITH, JOHN||ACME|"}, {"SMITH, JOHN||ACME|"}, id="none"),
        # The new key that agrees does not carry the one that does not.
        pytest.param(
            [FED],
            {"SMITH, JOHN|02138|ZENITH|", "SMITH, JOHN|02140|ZENITH|"},
            {"SMITH, JOHN|02140|ZENITH|"},
            id="each by itself",
        ),
        pytest.param(
            [FED],
            {"SMITH, JOHN B|02138||", "SMITH, JOHN C|02138||", "SMITH, JOHN|02138|ZENITH|"},
            {"SMITH, JOHN B|02138||", "SMITH, JOHN C|02138||", "SMITH, JOHN|02138|ZENITH|"},
            id="two new initials refuse all",
        ),
        pytest.param([], {"ROE, ANN C|1||", "ROE, ANN D|2||"}, set[str](), id="new keys alone"),
    ],
)
def test_the_new_keys_a_standing_cluster_refuses(
    standing: list[str], new: set[str], refused: set[str]
) -> None:
    with duckdb.connect() as con:
        # A cluster apart, that nothing joins and whose own two initials are not this run's matter.
        apart = ["ROE, ANN C|02138||", "ROE, ANN D|02138||"]
        con.execute(
            "CREATE TABLE cluster AS SELECT unnest($keys::VARCHAR[]) AS contributor_key,"
            " unnest($ids::VARCHAR[]) AS cluster_id",
            {
                "keys": [*standing, *sorted(new), *apart],
                "ids": ["one"] * (len(standing) + len(new)) + ["apart"] * 2,
            },
        )
        for table, keys in (("known", [*standing, *apart]), ("new_key", sorted(new))):
            con.execute(
                f"CREATE TABLE {table} AS SELECT unnest($keys::VARCHAR[]) AS contributor_key",
                {"keys": keys},
            )

        count = join_guard.refuse(con, new_keys="new_key", standing="known")

        found = {
            key for (key,) in con.execute("SELECT contributor_key FROM refused_key").fetchall()
        }
        assert found == refused
        assert count == len(refused)


def test_a_returning_key_is_not_refused_and_counts_as_standing() -> None:
    # `resolve --full` had dropped both of the donor's keys: they are linked as new keys are.
    with duckdb.connect() as con:
        con.execute(
            """
            CREATE TABLE cluster AS SELECT 'one' AS cluster_id, unnest([
                'SMITH, JOHN|02138||', 'SMITH, JOHN|02140||', 'SMITH, JOHN|02140|ACME|'
            ]) AS contributor_key
            """
        )
        con.execute("CREATE TABLE new_key AS SELECT contributor_key FROM cluster")
        con.execute(
            "CREATE TABLE known AS FROM new_key WHERE NOT contains(contributor_key, 'ACME')"
        )

        assert join_guard.refuse(con, new_keys="new_key", standing="known") == 0
        con.execute("DELETE FROM known WHERE contains(contributor_key, '02140')")
        assert join_guard.refuse(con, new_keys="new_key", standing="known") == 2
