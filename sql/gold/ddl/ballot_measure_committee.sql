CREATE TABLE gold_build.ballot_measure_committee (
    measure_id text NOT NULL,
    committee_id text NOT NULL,
    cycle integer NOT NULL,
    side text NOT NULL,
    name text,
    raised numeric(16, 2),
    in_kind numeric(16, 2),
    is_shared boolean NOT NULL,
    PRIMARY KEY (measure_id, committee_id)
);
