CREATE TABLE gold_build.donor_jurisdiction (
    donor_id bigint NOT NULL,
    jurisdiction text NOT NULL,
    amount numeric(16, 2) NOT NULL,
    contribution_count integer NOT NULL,
    PRIMARY KEY (donor_id, jurisdiction)
);
