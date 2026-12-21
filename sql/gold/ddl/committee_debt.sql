CREATE TABLE gold_build.committee_debt (
    committee_id text NOT NULL,
    cycle integer NOT NULL,
    rank integer NOT NULL,
    creditor_name text,
    creditor_entity_type text,
    purpose text,
    balance numeric(16, 2),
    balance_as_of date,
    PRIMARY KEY (committee_id, cycle, rank)
);
