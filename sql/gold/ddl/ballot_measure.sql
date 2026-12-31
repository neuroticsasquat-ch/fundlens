CREATE TABLE gold_build.ballot_measure (
    measure_id text PRIMARY KEY,
    jurisdiction text NOT NULL,
    cycle integer NOT NULL,
    number integer NOT NULL,
    title text NOT NULL,
    election_date date,
    raised_support numeric(16, 2),
    raised_oppose numeric(16, 2),
    in_kind_support numeric(16, 2),
    in_kind_oppose numeric(16, 2),
    spending_support numeric(16, 2),
    spending_oppose numeric(16, 2),
    committee_count_support integer NOT NULL,
    committee_count_oppose integer NOT NULL,
    UNIQUE (jurisdiction, cycle, number)
);
