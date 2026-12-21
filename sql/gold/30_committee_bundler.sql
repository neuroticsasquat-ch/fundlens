-- committee_bundler (every-FEC-dollar spec §9, NEU-3156): each bundler a committee's counted Form
-- 3L reports name in a cycle (silver `bundler`), for the candidate page through `candidate_id`. A
-- row is one bundler on one report, so a lobbyist named on two reports is two rows: a report lists
-- what was bundled in its own period and restates none. Ranked by the amount, then the bundler's
-- name and the report's coverage end; the whole list, with no cap: the amounts are a total only
-- over the whole.
--
-- A bundled amount is already counted as the individuals' gifts and is in no total: nothing here
-- adds to a figure of committee_cycle, whose bundled_total is the reports' own totals, not these
-- rows'. Only committees committee_cycle holds are listed.
--
-- candidate_id is the candidate the committee is credited to in the cycle (`credited`, which
-- 01_candidate_cycle.sql builds: a principal or authorized committee, or the committee handed to a
-- second candidate whole), the id holding their money where it is an alias (candidate_redirect);
-- NULL for a committee credited to nobody (a party committee, a PAC), or to a candidate
-- candidate_cycle holds no row of.
CREATE TABLE committee_bundler AS
WITH credit AS (
    SELECT
        credited.cycle,
        credited.committee_id,
        candidate_cycle.candidate_id
    FROM credited
    LEFT JOIN candidate_redirect AS redirect ON redirect.old_candidate_id = credited.candidate_id
    JOIN candidate_cycle
        ON candidate_cycle.cycle = credited.cycle
        AND candidate_cycle.candidate_id = coalesce(redirect.candidate_id, credited.candidate_id)
)
SELECT
    bundler.committee_id,
    CAST(bundler.cycle AS INTEGER) AS cycle,
    CAST(
        row_number() OVER (
            PARTITION BY bundler.cycle, bundler.committee_id
            ORDER BY
                bundler.amount DESC NULLS LAST,
                bundler.bundler_name,
                bundler.coverage_end,
                bundler.source_record_id
        ) AS INTEGER
    ) AS rank,
    credit.candidate_id,
    bundler.bundler_name,
    bundler.bundler_entity_type,
    bundler.city,
    bundler.state,
    bundler.employer,
    bundler.occupation,
    CAST(bundler.amount AS DECIMAL(16, 2)) AS amount,
    bundler.coverage_start,
    bundler.coverage_end
FROM silver.bundler AS bundler
JOIN committee_cycle USING (cycle, committee_id)
LEFT JOIN credit USING (cycle, committee_id);
