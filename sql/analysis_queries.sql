-- Analysis queries. Run with: python src/run_queries.py
-- "Latest 12 months" means 2025-12-01 to 2026-11-30 (SYNTHETIC data).
-- Queries named real_* use REAL OPM records only.

-- name: headcount_trend
-- Question: how has headcount moved month by month?
WITH monthly AS (
    SELECT month_end, COUNT(*) AS headcount FROM fact_headcount GROUP BY month_end
)
SELECT month_end, headcount,
       headcount - LAG(headcount) OVER (ORDER BY month_end) AS change_vs_previous_month,
       headcount - LAG(headcount, 12) OVER (ORDER BY month_end) AS change_vs_last_year
FROM monthly ORDER BY month_end;

-- name: annual_attrition
-- Question: is attrition getting better or worse year on year? (2026 = Jan-Nov)
WITH heads AS (
    SELECT substr(month_end, 1, 4) AS year, COUNT(*) * 1.0 / COUNT(DISTINCT month_end) AS avg_headcount
    FROM fact_headcount GROUP BY 1
),
leavers AS (
    SELECT substr(exit_date, 1, 4) AS year, COUNT(*) AS exits,
           SUM(CASE WHEN exit_type = 'Voluntary' THEN 1 ELSE 0 END) AS voluntary_exits
    FROM fact_exit GROUP BY 1
)
SELECT h.year, ROUND(h.avg_headcount, 1) AS avg_headcount, l.exits, l.voluntary_exits,
       ROUND(100.0 * l.exits / h.avg_headcount, 2) AS attrition_pct,
       ROUND(100.0 * l.exits / h.avg_headcount
             - LAG(100.0 * l.exits / h.avg_headcount) OVER (ORDER BY h.year), 2) AS change_points
FROM heads h LEFT JOIN leavers l ON l.year = h.year
ORDER BY h.year;

-- name: attrition_by_department
-- Question: which departments lose the most people relative to their size?
WITH heads AS (
    SELECT department_id, COUNT(*) * 1.0 / COUNT(DISTINCT month_end) AS avg_headcount
    FROM fact_headcount WHERE month_end BETWEEN '2025-12-01' AND '2026-11-30'
    GROUP BY department_id
),
leavers AS (
    SELECT e.department_id, COUNT(*) AS exits
    FROM fact_exit x INNER JOIN dim_employee e ON e.employee_id = x.employee_id
    WHERE x.exit_date BETWEEN '2025-12-01' AND '2026-11-30'
    GROUP BY e.department_id
)
SELECT d.department, ROUND(h.avg_headcount, 1) AS avg_headcount,
       COALESCE(l.exits, 0) AS exits,
       ROUND(100.0 * COALESCE(l.exits, 0) / h.avg_headcount, 2) AS attrition_pct,
       RANK() OVER (ORDER BY 1.0 * COALESCE(l.exits, 0) / h.avg_headcount DESC) AS attrition_rank
FROM dim_department d
INNER JOIN heads h ON h.department_id = d.department_id
LEFT JOIN leavers l ON l.department_id = d.department_id
ORDER BY attrition_rank;

-- name: top_reasons_by_department
-- Question: what are the three main reasons people leave each department (all years)?
WITH counted AS (
    SELECT d.department, x.exit_reason, COUNT(*) AS exits
    FROM fact_exit x
    INNER JOIN dim_employee e ON e.employee_id = x.employee_id
    INNER JOIN dim_department d ON d.department_id = e.department_id
    GROUP BY d.department, x.exit_reason
),
ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY department ORDER BY exits DESC, exit_reason) AS position
    FROM counted
)
SELECT department, position, exit_reason, exits FROM ranked WHERE position <= 3
ORDER BY department, position;

-- name: attrition_by_tenure
-- Question: at what length of service do people leave (latest 12 months)?
WITH heads AS (
    SELECT tenure_band, COUNT(*) / 12.0 AS avg_headcount FROM fact_headcount
    WHERE month_end BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY tenure_band
),
leavers AS (
    SELECT tenure_band, COUNT(*) AS exits FROM fact_exit
    WHERE exit_date BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY tenure_band
)
SELECT h.tenure_band, ROUND(h.avg_headcount, 1) AS avg_headcount, COALESCE(l.exits, 0) AS exits,
       ROUND(100.0 * COALESCE(l.exits, 0) / h.avg_headcount, 2) AS attrition_pct
FROM heads h LEFT JOIN leavers l USING (tenure_band)
ORDER BY CASE h.tenure_band WHEN '0-1 years' THEN 1 WHEN '1-3 years' THEN 2
         WHEN '3-5 years' THEN 3 WHEN '5-10 years' THEN 4 ELSE 5 END;

-- name: attrition_by_age
-- Question: which age groups leave most (latest 12 months)?
WITH heads AS (
    SELECT e.age_band, COUNT(*) / 12.0 AS avg_headcount
    FROM fact_headcount h INNER JOIN dim_employee e USING (employee_id)
    WHERE h.month_end BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY e.age_band
),
leavers AS (
    SELECT e.age_band, COUNT(*) AS exits
    FROM fact_exit x INNER JOIN dim_employee e USING (employee_id)
    WHERE x.exit_date BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY e.age_band
)
SELECT h.age_band, ROUND(h.avg_headcount, 1) AS avg_headcount, COALESCE(l.exits, 0) AS exits,
       ROUND(100.0 * COALESCE(l.exits, 0) / h.avg_headcount, 2) AS attrition_pct
FROM heads h LEFT JOIN leavers l USING (age_band) ORDER BY h.age_band;

-- name: monthly_exits_running_total
-- Question: how do exits build up through each year?
WITH monthly AS (
    SELECT substr(exit_date, 1, 7) AS year_month, COUNT(*) AS exits FROM fact_exit GROUP BY 1
)
SELECT year_month, exits,
       SUM(exits) OVER (PARTITION BY substr(year_month, 1, 4) ORDER BY year_month) AS year_to_date
FROM monthly ORDER BY year_month;

-- name: recruitment_by_source
-- Question: which recruitment sources convert best and fill roles fastest?
-- (applications made in the latest 12 months; sources with 100+ applications)
SELECT source,
       COUNT(*) AS applications,
       COUNT(interview_date) AS interviews,
       COUNT(hire_date) AS hires,
       ROUND(100.0 * COUNT(hire_date) / NULLIF(COUNT(interview_date), 0), 2) AS interview_to_hire_pct,
       ROUND(AVG(days_to_hire), 1) AS avg_days_to_hire,
       DENSE_RANK() OVER (ORDER BY 1.0 * COUNT(hire_date) / NULLIF(COUNT(interview_date), 0) DESC) AS conversion_rank
FROM fact_application
WHERE application_date BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY source
HAVING COUNT(*) >= 100
ORDER BY conversion_rank;

-- name: department_performance
-- Question: which departments rate above the company average in the latest review?
SELECT d.department,
       COUNT(*) AS reviews,
       ROUND(AVG(p.rating), 2) AS avg_rating,
       ROUND(AVG(p.target_achievement_pct), 1) AS avg_target_pct,
       ROUND(AVG(p.training_hours), 1) AS avg_training_hours,
       CASE WHEN AVG(p.rating) > (SELECT AVG(rating) FROM fact_performance WHERE review_year = 2026)
            THEN 'Above company' ELSE 'At or below company' END AS position
FROM fact_performance p
INNER JOIN dim_employee e ON e.employee_id = p.employee_id
INNER JOIN dim_department d ON d.department_id = e.department_id
WHERE p.review_year = 2026
GROUP BY d.department
ORDER BY avg_rating DESC;

-- name: rating_distribution
-- Question: how are ratings spread, and do higher-rated staff train more?
SELECT rating, COUNT(*) AS reviews,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct,
       ROUND(AVG(training_hours), 1) AS avg_training_hours
FROM fact_performance WHERE rating IS NOT NULL
GROUP BY rating ORDER BY rating;

-- name: demographics
-- Question: what is the gender mix in each age group today?
SELECT e.age_band,
       COUNT(*) AS headcount,
       SUM(CASE WHEN e.gender = 'Female' THEN 1 ELSE 0 END) AS female,
       SUM(CASE WHEN e.gender = 'Male' THEN 1 ELSE 0 END) AS male,
       SUM(CASE WHEN e.gender = 'Non-binary' THEN 1 ELSE 0 END) AS non_binary,
       SUM(CASE WHEN e.gender = 'Not recorded' THEN 1 ELSE 0 END) AS not_recorded
FROM fact_headcount h INNER JOIN dim_employee e USING (employee_id)
WHERE h.month_end = (SELECT MAX(month_end) FROM fact_headcount)
GROUP BY e.age_band ORDER BY e.age_band;

-- name: absence_by_department
-- Question: where is absence highest (latest 12 months)?
SELECT d.department,
       ROUND(100.0 * SUM(a.absence_days)
             / NULLIF(SUM(CASE WHEN a.absence_days IS NOT NULL THEN a.working_days END), 0), 2) AS absence_pct,
       SUM(a.leave_days) AS leave_days
FROM fact_attendance a
INNER JOIN dim_employee e USING (employee_id)
INNER JOIN dim_department d USING (department_id)
WHERE a.month_end BETWEEN '2025-12-01' AND '2026-11-30'
GROUP BY d.department ORDER BY absence_pct DESC;

-- name: first_increment_and_exit
-- Question: did people who left get a smaller first pay rise than those who stayed?
WITH steps AS (
    SELECT employee_id, pay_year,
           ROW_NUMBER() OVER (PARTITION BY employee_id ORDER BY pay_year) AS step,
           LEAD(increment_pct) OVER (PARTITION BY employee_id ORDER BY pay_year) AS next_increment
    FROM fact_salary
)
SELECT CASE WHEN x.employee_id IS NULL THEN 'Still employed' ELSE 'Left' END AS status,
       COUNT(*) AS employees, ROUND(AVG(s.next_increment), 2) AS avg_first_increment_pct
FROM steps s LEFT JOIN fact_exit x ON x.employee_id = s.employee_id
WHERE s.step = 1 AND s.next_increment IS NOT NULL
GROUP BY status ORDER BY status;

-- name: real_monthly
-- Question (REAL): how did the agency's workforce change, with deferred resignations shown separately?
WITH heads AS (SELECT month, COUNT(*) AS headcount FROM real_headcount GROUP BY month),
hires AS (SELECT month, COUNT(*) AS hires FROM real_hire GROUP BY month),
seps AS (
    SELECT month,
           SUM(CASE WHEN drp_indicator = 'Y' THEN 1 ELSE 0 END) AS deferred_resignations,
           SUM(CASE WHEN drp_indicator <> 'Y' THEN 1 ELSE 0 END) AS other_separations
    FROM real_separation GROUP BY month
)
SELECT h.month, h.headcount,
       h.headcount - LAG(h.headcount) OVER (ORDER BY h.month) AS headcount_change,
       COALESCE(n.hires, 0) AS hires,
       COALESCE(s.deferred_resignations, 0) AS deferred_resignations,
       COALESCE(s.other_separations, 0) AS other_separations
FROM heads h
LEFT JOIN hires n ON n.month = h.month
LEFT JOIN seps s ON s.month = h.month
ORDER BY h.month;

-- name: real_separation_types
-- Question (REAL): how did people leave from Jan 2025 to Oct 2026?
SELECT category, exit_group, COUNT(*) AS separations
FROM real_separation
GROUP BY category, exit_group ORDER BY separations DESC;

-- name: real_annual_rates
-- Question (REAL): what share of average headcount left each year, split by deferred resignation?
-- 2026 covers January to October only.
WITH heads AS (
    SELECT month / 100 AS year, COUNT(*) * 1.0 / COUNT(DISTINCT month) AS avg_headcount
    FROM real_headcount WHERE month >= 202501 GROUP BY month / 100
),
seps AS (
    SELECT month / 100 AS year,
           SUM(CASE WHEN drp_indicator = 'Y' THEN 1 ELSE 0 END) AS deferred_resignations,
           SUM(CASE WHEN drp_indicator <> 'Y' THEN 1 ELSE 0 END) AS other_separations
    FROM real_separation GROUP BY month / 100
)
SELECT h.year, ROUND(h.avg_headcount, 1) AS avg_headcount, s.deferred_resignations, s.other_separations,
       ROUND(100.0 * (s.deferred_resignations + s.other_separations) / h.avg_headcount, 2) AS total_rate_pct,
       ROUND(100.0 * s.other_separations / h.avg_headcount, 2) AS rate_excluding_deferred_pct
FROM heads h INNER JOIN seps s ON s.year = h.year ORDER BY h.year;

-- name: real_age_service_pay
-- Question (REAL): who is in the workforce today, by age band?
SELECT age_bracket, COUNT(*) AS headcount,
       ROUND(AVG(service_years), 1) AS avg_service_years,
       ROUND(AVG(pay), 0) AS avg_basic_pay,
       SUM(CASE WHEN pay IS NULL THEN 1 ELSE 0 END) AS pay_not_published
FROM real_headcount WHERE month = (SELECT MAX(month) FROM real_headcount)
GROUP BY age_bracket ORDER BY age_bracket;

-- name: real_groups
-- Question (REAL): which occupational groups (10+ exits) had the most separations?
SELECT occupational_group, COUNT(*) AS separations,
       SUM(CASE WHEN drp_indicator = 'Y' THEN 1 ELSE 0 END) AS deferred_resignations
FROM real_separation
GROUP BY occupational_group HAVING COUNT(*) >= 10
ORDER BY separations DESC;
