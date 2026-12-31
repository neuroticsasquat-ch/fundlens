CREATE TABLE gold_build.ballot_measure_top_donor (
    measure_id text NOT NULL,
    side text NOT NULL,
    rank integer NOT NULL,
    kind text NOT NULL,
    donor_id bigint,
    organization_key text,
    committee_id text,
    contributor_key text,
    name text,
    amount numeric(16, 2) NOT NULL,
    PRIMARY KEY (measure_id, side, rank)
);
