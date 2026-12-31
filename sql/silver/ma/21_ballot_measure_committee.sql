-- ballot_measure_committee (state foundation spec §7): one row per committee on a side of a
-- measure, as the API lists them, never read from a committee's name. One on several measures has
-- a row for each, and its money is in each one's: never split, never added up across them. A
-- committee that has filed no report in the cycle is listed and is in no other table.
CREATE TABLE ballot_measure_committee AS
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    'ocpf' AS source,
    '{jurisdiction}' AS jurisdiction,
    '{jurisdiction}-{cycle}-question-' || number AS measure_id,
    '{jurisdiction}-' || cpf_id AS committee_id,
    side
FROM ocpf_measure_committee;
