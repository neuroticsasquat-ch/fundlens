-- ballot_measure (state foundation spec §7): one row per ballot measure of the cycle, from the
-- API's list (`states/ma/measures.py`). A town's own question is no measure.
--
-- OCPF gives a measure's year and no date. It is voted on at the biennial state election, the Tuesday after the first Monday of November: the Tuesday from the 2nd to the 8th.
CREATE TABLE ballot_measure AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    '{jurisdiction}' AS jurisdiction,
    '{jurisdiction}-{cycle}-question-' || number AS measure_id,
    number,
    title,
    CAST(
        make_date(ballot_year, 11, 2)
            + CAST((9 - isodow(make_date(ballot_year, 11, 2))) % 7 AS INTEGER)
        AS DATE
    ) AS election_date
FROM ocpf_measure;
