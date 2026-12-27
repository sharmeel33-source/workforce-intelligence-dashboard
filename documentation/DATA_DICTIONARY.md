# Data dictionary

## SYNTHETIC raw files (`data/raw/synthetic`)
| File | Columns | Deliberate errors |
|---|---|---|
| employees.csv | employee_id, age, gender, department, location, hire_date | 25 duplicate rows, 40 blank gender, 30 blank location, 6 impossible ages, 60 messy department names, 35 dd/mm/yyyy dates, 8 impossible hire dates |
| attrition.csv | employee_id, resignation_date, exit_date, exit_reason, exit_type | 10 duplicates, 20 dd/mm/yyyy dates |
| attendance_2023..2026.csv | employee_id, month_end, working_days, absence_days, leave_days | 50 duplicates, 40 blank and 15 impossible absence values |
| recruitment.csv | application_id, department, source, application_date, interview_date, offer_date, hire_date, employee_id | 20 duplicates, 200 upper-case sources |
| performance.xlsx | employee_id, review_year, review_date, rating (1-5), target_achievement_pct, training_hours | 10 duplicates, 30 blank ratings |
| salary.xlsx | employee_id, effective_date, salary_band (B1-B5), annual_salary (USD), increment_pct | 10 duplicates |
| departments.csv, locations.csv | lookup tables (location adds country and region) | none |

Salary bands: B1 below 50,000; B2 to 65,000; B3 to 80,000; B4 to 100,000; B5 above.

## REAL extracts (`data/processed/real`), original OPM column names
| Column | Meaning | Note |
|---|---|---|
| file_month | Monthly OPM file the row came from | added by the download script |
| snapshot_yyyymm | Month of the headcount snapshot | employment only |
| personnel_action_effective_date_yyyymm | Month the hire or separation took effect | actions only |
| accession_category / separation_category | Type of action | |
| drp_indicator | Y = deferred resignation | separations only |
| agency_code, agency | Always SB, Small Business Administration | |
| age_bracket | Age band | no exact age |
| length_of_service_years | Federal service | not time at this agency |
| annualized_adjusted_basic_pay | Basic pay, USD | may be `REDACTED` |
| occupational_group, occupational_category | Type of work | |
| duty_station_state | State | may be `REDACTED` |
| work_schedule, supervisory_status, education_level_bracket, grade, pay_plan_code, appointment_type | Job attributes | |

Versions and row counts of every downloaded file are in `opm_manifest.json`.

## Transformations
| Step | SYNTHETIC | REAL |
|---|---|---|
| Duplicates | exact duplicates removed | **never removed** (no person ID) |
| Dates | two formats accepted; impossible dates become blank | month numbers kept |
| Missing values | gender "Not recorded", location "Unknown"; rows without a hire date dropped | `REDACTED` pay becomes blank |
| Filters | none | agency SB; actions effective Jan 2025 onwards |
| Derived | age band, tenure band, month-end snapshot, pay year (April-March), days to hire | age order, service band, exit group |

## Model tables
Dimensions: Dim_Date, Dim_Department, Dim_Location, Dim_Employee, Dim_TenureBand, Real_Month.
Facts: Fact_Headcount (employee x month-end), Fact_Exit, Fact_Hire, Fact_Application, Fact_Attendance, Fact_Performance, Fact_Salary, Real_Headcount, Real_Hire, Real_Separation.
