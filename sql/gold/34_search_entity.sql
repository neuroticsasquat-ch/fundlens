-- search_entity (spec §7.1): what `GET /v1/search` matches by trigram. One row per candidate,
-- committee, race, donor, payee and ballot measure, across every cycle (NEU-2059): a candidate or committee by its
-- newest name, weighed by its money in every cycle; not per candidate alias (NEU-2127), which
-- candidate_cycle leaves out. weight orders ties in the search results; aliases is a second string
-- to match on (the race's slug, the candidate's principal committee, the committee's connected
-- organisation, the donor's other spellings of their name, most money first). A donor's weight is
-- their total; one known only from JFC attributions weighs 0 and is still found. A payee
-- (every-FEC-dollar spec §5.5) is one with a page (payee, 22_payee.sql), by its display_name, its
-- aliases the key's other reported spellings, most payee dollars first, weighed by its payee
-- dollars over every cycle; a person's key and a name that names nobody have no page, so no row.
-- A ballot measure (state foundation spec §7) is named by its cycle, state, number and title, its
-- alias its page's path, weighed by what both its sides raised.
-- jurisdiction is the candidate's, committee's, race's or measure's; NULL for a donor or a payee, the two
-- every jurisdiction shares (state foundation spec §3.4). A state race's name is its slug's words,
-- which name any office and district a state has, since there is no list of them here. Money of a
-- kind a state's build does not hold is NULL, and weighs nothing.
-- A committee `cm` names in no cycle, only ever a skeleton row (its id and a filing frequency of
-- `T`, every other column blank: 06_committee.sql, NEU-2296), and a candidate `cn` names in no
-- cycle (05_candidate.sql, NEU-2323), have no name to match on, so they are left out, as a donor
-- with no display_name is; their pages are still there under their ids. A candidate's principal
-- committee's name is not the candidate's, so it does not stand in for one.
CREATE TABLE search_entity AS
SELECT
    'candidate' AS kind,
    candidate.candidate_id AS id,
    candidate.jurisdiction,
    candidate.name,
    principal.name AS aliases,
    money.weight
FROM candidate
JOIN (
    SELECT
        candidate_id,
        CAST(sum(total_individual + coalesce(total_committee, 0)) AS DECIMAL(16, 2)) AS weight
    FROM candidate_cycle
    GROUP BY candidate_id
) AS money USING (candidate_id)
LEFT JOIN (
    SELECT candidate_id, principal_committee_id
    FROM silver.candidate
    WHERE alias_of IS NULL
    QUALIFY row_number() OVER (PARTITION BY candidate_id ORDER BY cycle DESC) = 1
) AS newest USING (candidate_id)
LEFT JOIN committee AS principal ON principal.committee_id = newest.principal_committee_id
WHERE candidate.name IS NOT NULL
UNION ALL
SELECT
    'committee' AS kind,
    committee.committee_id AS id,
    committee.jurisdiction,
    committee.name,
    committee.connected_org AS aliases,
    money.weight
FROM committee
JOIN (
    SELECT
        committee_id,
        CAST(sum(total_individual + coalesce(total_from_committees, 0)) AS DECIMAL(16, 2)) AS weight
    FROM committee_cycle
    GROUP BY committee_id
) AS money USING (committee_id)
WHERE committee.name IS NOT NULL
UNION ALL
SELECT
    'race' AS kind,
    race_id AS id,
    jurisdiction,
    -- A readable label: '2024 President', '2024 Senate MD', '2024 House MD-05', '… special'; a
    -- state's '2024 MA House 3rd Suffolk', from 'ma/2024/house/3rd-suffolk'.
    CAST(cycle AS VARCHAR)
        || CASE
            WHEN jurisdiction <> 'US' THEN ' ' || jurisdiction || ' ' || array_to_string(
                list_transform(
                    regexp_split_to_array(
                        regexp_replace(slug, '^[^/]+/[^/]+/|-special$', '', 'g'), '[/-]'
                    ),
                    lambda word: CASE
                        WHEN word IN ('and', 'of', 'the') THEN word
                        ELSE upper(word[1]) || word[2:]
                    END
                ),
                ' '
            )
            WHEN office = 'P' THEN ' President'
            WHEN office = 'S' THEN ' Senate ' || state
            ELSE ' House ' || state || '-' || district
        END
        || CASE WHEN is_special THEN ' special' ELSE '' END AS name,
    slug AS aliases,
    total_individual AS weight
FROM race
UNION ALL
SELECT
    'donor' AS kind,
    CAST(donor.donor_id AS VARCHAR) AS id,
    CAST(NULL AS VARCHAR) AS jurisdiction,
    donor.display_name AS name,
    spellings.aliases,
    donor.total_all_cycles AS weight
FROM donor
LEFT JOIN (
    SELECT donor_id, string_agg(value, '; ' ORDER BY amount DESC, contributions DESC, value) AS aliases
    FROM (
        -- donor_variant has a row for each of a spelling's federal and state lines.
        SELECT donor_id, value, sum(amount) AS amount, sum(contributions) AS contributions
        FROM donor_variant
        WHERE field = 'name'
        GROUP BY donor_id, value
    )
    JOIN donor USING (donor_id)
    WHERE value <> donor.display_name
    GROUP BY donor_id
) AS spellings USING (donor_id)
WHERE donor.display_name IS NOT NULL
UNION ALL
SELECT
    'payee' AS kind,
    payee.payee_id AS id,
    CAST(NULL AS VARCHAR) AS jurisdiction,
    payee.display_name AS name,
    spellings.aliases,
    payee.total_all_cycles AS weight
FROM payee
LEFT JOIN (
    SELECT
        payee_key,
        string_agg(payee_name, '; ' ORDER BY amount DESC, rows DESC, payee_name) AS aliases
    FROM (
        SELECT payee_key, payee_name, sum(amount) AS amount, count(*) AS rows
        FROM payee_row
        GROUP BY payee_key, payee_name
    )
    JOIN payee USING (payee_key)
    WHERE payee_name <> payee.display_name
    GROUP BY payee_key
) AS spellings USING (payee_key)
UNION ALL
SELECT
    'ballot_measure' AS kind,
    measure_id AS id,
    jurisdiction,
    -- '2024 MA Question 1: An Example Measure', from 'ma/2024/question/1'
    cycle || ' ' || jurisdiction || ' Question ' || number || ': ' || title AS name,
    lower(jurisdiction) || '/' || cycle || '/question/' || number AS aliases,
    CAST(coalesce(raised_support, 0) + coalesce(raised_oppose, 0) AS DECIMAL(16, 2)) AS weight
FROM ballot_measure;
