-- SYNTHETIC data cleaning: staging text -> typed star schema.
-- The Power Query steps in the dashboard apply the SAME rules:
--   1. trim text; match department names ignoring case
--   2. remove duplicate rows
--   3. accept dates as yyyy-mm-dd or dd/mm/yyyy; anything else becomes NULL
--   4. drop employees without a usable hire date (and their records)
--   5. missing gender -> 'Not recorded'; missing location -> 'Unknown'
--   6. age outside 16-75 -> NULL; impossible or missing absence -> NULL

-- Calendar used by the month-end snapshot.
INSERT INTO dim_date
WITH RECURSIVE calendar(d) AS (
    SELECT '2023-01-01'
    UNION ALL
    SELECT date(d, '+1 day') FROM calendar WHERE d < '2026-11-30'
)
SELECT d,
       CAST(strftime('%Y', d) AS INTEGER),
       CAST(strftime('%m', d) AS INTEGER),
       strftime('%Y-%m', d),
       CASE WHEN strftime('%m', d) <> strftime('%m', date(d, '+1 day')) THEN 1 ELSE 0 END
FROM calendar;

INSERT INTO dim_department SELECT CAST(department_id AS INTEGER), TRIM(department) FROM stg_departments;
INSERT INTO dim_location SELECT CAST(location_id AS INTEGER), location, country, region FROM stg_locations;

-- Employees: parse dates, standardise text, attach lookups, then attach exits.
INSERT INTO dim_employee
WITH deduplicated AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY rowid) AS rn FROM stg_employees
),
parsed AS (
    SELECT employee_id,
           CASE WHEN CAST(age AS INTEGER) BETWEEN 16 AND 75 THEN CAST(age AS INTEGER) END AS age,
           CASE WHEN TRIM(gender) = '' THEN 'Not recorded' ELSE TRIM(gender) END AS gender,
           LOWER(TRIM(department)) AS department_key,
           CASE WHEN TRIM(location) = '' THEN 'Unknown' ELSE TRIM(location) END AS location,
           CASE WHEN hire_date LIKE '__/__/____'
                THEN substr(hire_date, 7, 4) || '-' || substr(hire_date, 4, 2) || '-' || substr(hire_date, 1, 2)
                ELSE hire_date END AS hire_iso
    FROM deduplicated WHERE rn = 1
),
exits AS (
    SELECT DISTINCT employee_id,
           CASE WHEN exit_date LIKE '__/__/____'
                THEN substr(exit_date, 7, 4) || '-' || substr(exit_date, 4, 2) || '-' || substr(exit_date, 1, 2)
                ELSE exit_date END AS exit_iso
    FROM stg_attrition
)
SELECT p.employee_id,
       p.age,
       CASE WHEN p.age IS NULL THEN 'Unknown' WHEN p.age < 25 THEN 'Under 25'
            WHEN p.age < 35 THEN '25-34' WHEN p.age < 45 THEN '35-44'
            WHEN p.age < 55 THEN '45-54' ELSE '55+' END,
       p.gender,
       d.department_id,
       l.location_id,
       p.hire_iso,
       x.exit_iso
FROM parsed p
INNER JOIN dim_department d ON LOWER(d.department) = p.department_key
INNER JOIN dim_location l ON l.location = p.location
LEFT JOIN exits x ON x.employee_id = p.employee_id
WHERE date(p.hire_iso, '+0 days') = p.hire_iso;      -- rejects impossible dates

INSERT INTO fact_exit
SELECT e.employee_id,
       e.exit_date,
       a.resignation_date,
       a.exit_reason,
       a.exit_type,
       (julianday(e.exit_date) - julianday(e.hire_date)) / 365.25,
       CASE WHEN (julianday(e.exit_date) - julianday(e.hire_date)) / 365.25 < 1 THEN '0-1 years'
            WHEN (julianday(e.exit_date) - julianday(e.hire_date)) / 365.25 < 3 THEN '1-3 years'
            WHEN (julianday(e.exit_date) - julianday(e.hire_date)) / 365.25 < 5 THEN '3-5 years'
            WHEN (julianday(e.exit_date) - julianday(e.hire_date)) / 365.25 < 10 THEN '5-10 years'
            ELSE '10+ years' END
FROM dim_employee e
INNER JOIN (SELECT DISTINCT employee_id, resignation_date, exit_reason, exit_type FROM stg_attrition) a
        ON a.employee_id = e.employee_id;

INSERT INTO fact_salary
SELECT DISTINCT s.employee_id,
       s.effective_date,
       CAST(strftime('%Y', s.effective_date) AS INTEGER)
           - CASE WHEN CAST(strftime('%m', s.effective_date) AS INTEGER) < 4 THEN 1 ELSE 0 END,
       s.salary_band,
       CAST(s.annual_salary AS REAL),
       CAST(s.increment_pct AS REAL)
FROM stg_salary s
INNER JOIN dim_employee e ON e.employee_id = s.employee_id;

-- Month-end snapshot: employed on month_end if hired on/before it and not yet left.
INSERT INTO fact_headcount
SELECT c.date,
       e.employee_id,
       e.department_id,
       e.location_id,
       s.annual_salary,
       (julianday(c.date) - julianday(e.hire_date)) / 365.25,
       CASE WHEN (julianday(c.date) - julianday(e.hire_date)) / 365.25 < 1 THEN '0-1 years'
            WHEN (julianday(c.date) - julianday(e.hire_date)) / 365.25 < 3 THEN '1-3 years'
            WHEN (julianday(c.date) - julianday(e.hire_date)) / 365.25 < 5 THEN '3-5 years'
            WHEN (julianday(c.date) - julianday(e.hire_date)) / 365.25 < 10 THEN '5-10 years'
            ELSE '10+ years' END
FROM dim_date c
INNER JOIN dim_employee e
        ON e.hire_date <= c.date AND (e.exit_date IS NULL OR e.exit_date > c.date)
INNER JOIN fact_salary s
        ON s.employee_id = e.employee_id
       AND s.pay_year = c.year - CASE WHEN c.month_no < 4 THEN 1 ELSE 0 END
WHERE c.is_month_end = 1;

INSERT INTO fact_application
SELECT DISTINCT r.application_id,
       d.department_id,
       CASE LOWER(TRIM(r.source))
            WHEN 'linkedin' THEN 'LinkedIn' WHEN 'referral' THEN 'Referral'
            WHEN 'job board' THEN 'Job Board' WHEN 'career site' THEN 'Career Site'
            WHEN 'agency' THEN 'Agency' WHEN 'campus' THEN 'Campus' ELSE 'Other' END,
       r.application_date,
       NULLIF(r.interview_date, ''),
       NULLIF(r.offer_date, ''),
       NULLIF(r.hire_date, ''),
       NULLIF(r.employee_id, ''),
       CASE WHEN r.hire_date <> ''
            THEN CAST(julianday(r.hire_date) - julianday(r.application_date) AS INTEGER) END
FROM stg_recruitment r
INNER JOIN dim_department d ON LOWER(d.department) = LOWER(TRIM(r.department));

INSERT INTO fact_attendance
SELECT DISTINCT a.employee_id,
       a.month_end,
       CAST(a.working_days AS INTEGER),
       CASE WHEN a.absence_days = '' THEN NULL
            WHEN CAST(a.absence_days AS INTEGER) > CAST(a.working_days AS INTEGER) THEN NULL
            ELSE CAST(a.absence_days AS INTEGER) END,
       CAST(a.leave_days AS INTEGER)
FROM stg_attendance a
INNER JOIN dim_employee e ON e.employee_id = a.employee_id;

INSERT INTO fact_performance
SELECT DISTINCT p.employee_id,
       CAST(p.review_year AS INTEGER),
       p.review_date,
       CAST(NULLIF(p.rating, '') AS INTEGER),
       CAST(p.target_achievement_pct AS REAL),
       CAST(p.training_hours AS INTEGER)
FROM stg_performance p
INNER JOIN dim_employee e ON e.employee_id = p.employee_id;

-- REAL data: only typing. 'REDACTED' pay becomes NULL; rows are never removed.
CREATE TABLE real_headcount AS
SELECT CAST(file_month AS INTEGER) AS month, age_bracket,
       CAST(NULLIF(length_of_service_years, '') AS REAL) AS service_years,
       CASE WHEN annualized_adjusted_basic_pay IN ('', 'REDACTED') THEN NULL
            ELSE CAST(annualized_adjusted_basic_pay AS REAL) END AS pay,
       occupational_group, duty_station_state AS state
FROM stg_opm_employment;

CREATE TABLE real_hire AS
SELECT CAST(personnel_action_effective_date_yyyymm AS INTEGER) AS month,
       CAST(file_month AS INTEGER) AS file_month, accession_category AS category,
       age_bracket, occupational_group
FROM stg_opm_accessions
-- monthly files include late-reported actions; keep effective months in the study window
WHERE CAST(personnel_action_effective_date_yyyymm AS INTEGER) >= 202501;

CREATE TABLE real_separation AS
SELECT CAST(personnel_action_effective_date_yyyymm AS INTEGER) AS month,
       CAST(file_month AS INTEGER) AS file_month, separation_category AS category,
       drp_indicator,
       CASE WHEN drp_indicator = 'Y' THEN 'Deferred resignation' ELSE 'Other separation' END AS exit_group,
       age_bracket,
       CAST(NULLIF(length_of_service_years, '') AS REAL) AS service_years,
       occupational_group
FROM stg_opm_separations
WHERE CAST(personnel_action_effective_date_yyyymm AS INTEGER) >= 202501;
