-- `GET /v1/payee-lookup?q=` is a trigram word-similarity match on payee_key (every-FEC-dollar spec
-- §5.4, ADR-0013), as `/v1/search` is on search_entity's name. pg_trgm is created by the loader in
-- the default schema, never in gold_build, which the next publish drops.
CREATE INDEX payee_lookup_payee_key_trgm ON gold_build.payee_lookup USING gin (payee_key gin_trgm_ops);
