CREATE TABLE gold_build.committee_bundler (
    committee_id text NOT NULL,
    cycle integer NOT NULL,
    rank integer NOT NULL,
    candidate_id text,
    bundler_name text,
    bundler_entity_type text,
    city text,
    state text,
    employer text,
    occupation text,
    amount numeric(16, 2),
    coverage_start date,
    coverage_end date,
    PRIMARY KEY (committee_id, cycle, rank)
);
