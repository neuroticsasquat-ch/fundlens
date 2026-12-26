-- candidate (spec §4): one row per `cn` candidate, attached to the race for the seat it files for.
--
-- The district is two characters: FEC pads it and files Senate and President as '00', and a
-- blank or one-digit one is padded the same way (as `transform.seats.Filing.seat` reads it, so a
-- filing left without a race here is one `fundlens seats --report` recorded as unmatched).
--
-- A House filing's district is `cn`'s CAND_OFFICE_DISTRICT, unless `house_district`
-- (`fec/seats/house_districts.csv`, NEU-2293) gives the one it ran in. `cn` keeps the district of
-- the candidate's statement of candidacy, and in the first cycle on a new map that is often the
-- old map's number: 2012's `cn` files Michael Grimm and Mark Murphy, who ran in NY-11, under
-- NY-13, and Linda Sánchez, who won CA-38, under CA-39, so their money counted in the wrong race.
-- FEC's per-cycle candidate history and DIME carry the same stale number; FEC's election results
-- list each candidate under the district they ran in, and the file holds the 1992, 2002, 2012 and
-- 2022 filings where the two differ (1982's `cn` agrees with its results: NEU-2294). The corrected
-- district is the one this table keeps.
--
-- A House filing for a state whose one House seat this cycle is at-large (district '00': a state
-- with one seat, or a delegate's) stands in that seat whatever district `cn` gives it (NEU-2324).
-- `cn` files some of them under '01': 2004's Delaware and Montana members, and the Northern
-- Mariana Islands' delegate candidates of 2018, 2024 and 2026, which left `2026-H-MP-00` with no
-- candidate and 2024's without its winner, Kimberlyn King-Hinds. The rule reads the seats from
-- `race`, so it needs no list kept up: a state with several districts keeps the one filed, and a
-- delegate in a cycle their seat isn't up (Puerto Rico's in a midterm) still stands in no race.
-- `transform.seats.unmatched` applies the same rule.
--
-- Only a filing for this cycle's election (or the odd year before it, for a special held then)
-- stands in one of its races: `cn` also lists candidates registered for later cycles. But `cn`
-- gives each candidate only their latest election year, so a House member who won this cycle and
-- has already registered for the next election is listed with next cycle's year (NEU-2283: 25 of
-- 1998's incumbents, $14.30M), or now and then with the odd year after it (NEU-2287: Gene Taylor,
-- MS-05, 2001 in 2000's `cn`). A House filing for either year marked incumbent (`I`) held the
-- seat after this cycle's election, so it stands in this cycle's race for that seat too. That
-- holds in a census-year cycle as well, though the next election is the first on a new map:
-- NEU-2287 compared each of 1990–2020's 15 such filings with the same member's filing in the
-- previous cycle's `cn`, and none had moved district, so the census year's file still numbers
-- them from this cycle's map (1980's 10, with no 1978 file to compare, are taken to do the
-- same). A later filing marked `C` or `O`, and a Senate one (a senator whose seat isn't up),
-- stands in no race, except a Senate filing `senate_filing` (`fec/seats/senate_filings.csv`,
-- NEU-2607) lists: one FEC's candidate summary gives a result in this cycle's race for its
-- state, though `cn` files it for another year. Mark Neumann, `S8WI00158`, Feingold's 1998
-- opponent, is filed for 2000, and 1986's open-seat winners (McCain, Mikulski, Reid, …) for 1992.
-- No rule tells them apart: in 1980–2016, 1,751 Senate filings with money in a state whose seat
-- was up are filed for another year, and FEC's candidate summary gives 1,729 of them no result in
-- that cycle's race (`docs/measurements/senate-filings-outside-their-cycle.md`). `transform.seats.read_filings`
-- applies the same rule, and `sql/checks/silver_candidate_race.sql` checks every filing it
-- covers.
-- A filing whose (office, state, district) is no seat in the calendar gets no race (spec §5.2).
--
-- A seat with two races this cycle is a Senate special held beside the regular race for the
-- same seat (2018's Minnesota and Mississippi, 2020's Georgia, …). `cn` doesn't say which race a
-- filing is for, and both share the cycle's year (Tina Smith, `S8MN00578`, and Amy Klobuchar,
-- `S6MN00267`, both file for 2018), so `special_candidate` (`fec/seats/special_candidates.csv`,
-- NEU-2319) lists the filings FEC's election results put in the special. A filing it lists with
-- `race = 'special'` stands in the special; every other filing for the seat stands in the regular
-- race, among them the candidates the results list in both, whose one committee's money cannot be
-- split (`race = 'regular'`: all of 2022's and 2024's California specials, so those specials
-- have no candidate). A seat with one race, a special in a state with no regular race that cycle
-- included, takes every filing for it. `sql/checks/silver_candidate_special.sql` fails a build in
-- which a special beside a regular race is left with no candidate.
--
-- principal_committee_id is the committee `cn` names principal (CAND_PCC). In a cycle with no `ccl`
-- (before 2000, spec §4), a candidate whose CAND_PCC is blank takes the committee `cm` names
-- principal (designation P) for them instead, the lowest id should there be two; with `ccl`, as
-- 03_candidate_committee_link.sql links, CAND_PCC alone.
--
-- alias_of is empty here: 03_candidate_committee_link.sql sets it, from the links it builds.
-- on_ballot is a state's: `cn` does not say who is on the ballot.
CREATE TABLE candidate AS
WITH race_for_seat AS (
    SELECT
        race_id,
        office,
        state,
        district,
        is_special,
        count(*) OVER (PARTITION BY office, state, district) = 1 AS only_race
    FROM race
),
in_special AS (
    SELECT candidate_id FROM special_candidate WHERE race = 'special'
),
at_large AS (
    SELECT state FROM race WHERE office = 'H' GROUP BY state HAVING bool_and(district = '00')
),
filed AS (
    SELECT
        cn.*,
        CASE
            WHEN cn.CAND_OFFICE = 'H' AND cn.CAND_OFFICE_ST IN (SELECT state FROM at_large)
                THEN '00'
            WHEN cn.CAND_OFFICE = 'H' AND house_district.district IS NOT NULL
                THEN house_district.district
            WHEN length(trim(coalesce(cn.CAND_OFFICE_DISTRICT, ''))) < 2
                THEN lpad(trim(coalesce(cn.CAND_OFFICE_DISTRICT, '')), 2, '0')
            ELSE trim(cn.CAND_OFFICE_DISTRICT)
        END AS district
    FROM cn
    LEFT JOIN house_district ON house_district.candidate_id = cn.CAND_ID
),
named_principal AS (
    SELECT CAND_ID, min(CMTE_ID) AS committee_id
    FROM cm
    WHERE CMTE_DSGN = 'P' AND NOT EXISTS (SELECT 1 FROM ccl)
    GROUP BY CAND_ID
)
SELECT
    CAST({cycle} AS INTEGER) AS cycle,
    filed.CAND_ID AS candidate_id,
    'fec' AS source,
    'US' AS jurisdiction,
    filed.CAND_NAME AS name,
    filed.CAND_PTY_AFFILIATION AS party,
    filed.CAND_ELECTION_YR AS election_year,
    filed.CAND_OFFICE AS office,
    filed.CAND_OFFICE_ST AS state,
    filed.district,
    filed.CAND_ICI AS incumbent_challenger_open,
    filed.CAND_STATUS AS status,
    coalesce(nullif(trim(filed.CAND_PCC), ''), named_principal.committee_id)
        AS principal_committee_id,
    race_for_seat.race_id,
    NULL::VARCHAR AS alias_of,
    NULL::BOOLEAN AS on_ballot
FROM filed
LEFT JOIN in_special ON in_special.candidate_id = filed.CAND_ID
LEFT JOIN race_for_seat
    ON (
        filed.CAND_ELECTION_YR IN ({cycle} - 1, {cycle})
        OR (
            filed.CAND_OFFICE = 'H'
            AND filed.CAND_ELECTION_YR IN ({cycle} + 1, {cycle} + 2)
            AND filed.CAND_ICI = 'I'
        )
        OR (
            filed.CAND_OFFICE = 'S'
            AND filed.CAND_ID IN (SELECT candidate_id FROM senate_filing)
        )
    )
    AND race_for_seat.office = filed.CAND_OFFICE
    AND race_for_seat.state = filed.CAND_OFFICE_ST
    AND race_for_seat.district = filed.district
    AND (
        race_for_seat.only_race
        OR race_for_seat.is_special = (in_special.candidate_id IS NOT NULL)
    )
LEFT JOIN named_principal USING (CAND_ID);
