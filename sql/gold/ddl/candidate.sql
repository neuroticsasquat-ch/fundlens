CREATE TABLE gold_build.candidate (
    candidate_id text PRIMARY KEY,
    jurisdiction text NOT NULL,
    name text,
    party text,
    office text,
    state text,
    district text,
    cycles integer[] NOT NULL
);
