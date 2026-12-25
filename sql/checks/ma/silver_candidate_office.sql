-- Every candidate's office is one `states/ma/offices.csv` maps: an unmapped one would pass for a
-- candidate who names none (`N/A`), and stand in no race.
SELECT candidate.candidate_id, report.OCPF_Office AS office, report.OCPF_District AS district
FROM candidate
JOIN ocpf_latest_report AS report ON '{jurisdiction}-' || report.CPF_ID = candidate.candidate_id
WHERE report.OCPF_Office IS NULL
    OR report.OCPF_Office NOT IN (SELECT ocpf_office FROM office);
