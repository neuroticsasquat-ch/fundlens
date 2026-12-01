CREATE TABLE gold_build.payee_lookup (
    payee_key text NOT NULL,
    cycle integer NOT NULL,
    committee_id text NOT NULL,
    candidate_id text,
    name text NOT NULL,
    city text,
    state text,
    amount numeric(16, 2) NOT NULL,
    payment_count integer NOT NULL,
    PRIMARY KEY (payee_key, cycle, committee_id)
);
