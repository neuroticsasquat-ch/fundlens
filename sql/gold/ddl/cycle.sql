CREATE TABLE gold_build.cycle (
    jurisdiction text NOT NULL,
    cycle integer NOT NULL,
    race_count integer NOT NULL,
    contribution_count bigint NOT NULL,
    total_amount numeric(16, 2) NOT NULL,
    PRIMARY KEY (jurisdiction, cycle)
);
