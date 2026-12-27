-- Workforce Intelligence database (SQLite).
-- stg_*  : raw text exactly as received (created by src/load_db.py), SYNTHETIC
-- dim_/fact_ : cleaned SYNTHETIC star schema (filled by sql/cleaning.sql)
-- real_* : REAL OPM records for one agency. Never joined to synthetic tables.

CREATE TABLE dim_date (
    date        TEXT PRIMARY KEY,
    year        INTEGER NOT NULL,
    month_no    INTEGER NOT NULL,
    year_month  TEXT NOT NULL,
    is_month_end INTEGER NOT NULL
);

CREATE TABLE dim_department (
    department_id INTEGER PRIMARY KEY,
    department    TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_location (
    location_id INTEGER PRIMARY KEY,
    location    TEXT NOT NULL UNIQUE,
    country     TEXT NOT NULL,
    region      TEXT NOT NULL
);

CREATE TABLE dim_employee (
    employee_id   TEXT PRIMARY KEY,
    age           INTEGER,
    age_band      TEXT NOT NULL,
    gender        TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES dim_department(department_id),
    location_id   INTEGER NOT NULL REFERENCES dim_location(location_id),
    hire_date     TEXT NOT NULL,
    exit_date     TEXT
);

CREATE TABLE fact_exit (
    employee_id      TEXT PRIMARY KEY REFERENCES dim_employee(employee_id),
    exit_date        TEXT NOT NULL,
    resignation_date TEXT,
    exit_reason      TEXT NOT NULL,
    exit_type        TEXT NOT NULL,
    tenure_years     REAL NOT NULL,
    tenure_band      TEXT NOT NULL
);

CREATE TABLE fact_salary (
    employee_id    TEXT NOT NULL REFERENCES dim_employee(employee_id),
    effective_date TEXT NOT NULL,
    pay_year       INTEGER NOT NULL,          -- April to March
    salary_band    TEXT NOT NULL,
    annual_salary  REAL NOT NULL,
    increment_pct  REAL NOT NULL,
    PRIMARY KEY (employee_id, pay_year)
);

-- One row per employee per month-end on which they were employed.
CREATE TABLE fact_headcount (
    month_end     TEXT NOT NULL REFERENCES dim_date(date),
    employee_id   TEXT NOT NULL REFERENCES dim_employee(employee_id),
    department_id INTEGER NOT NULL,
    location_id   INTEGER NOT NULL,
    annual_salary REAL NOT NULL,
    tenure_years  REAL NOT NULL,
    tenure_band   TEXT NOT NULL,
    PRIMARY KEY (month_end, employee_id)
);

CREATE TABLE fact_application (
    application_id   TEXT PRIMARY KEY,
    department_id    INTEGER NOT NULL REFERENCES dim_department(department_id),
    source           TEXT NOT NULL,
    application_date TEXT NOT NULL,
    interview_date   TEXT,
    offer_date       TEXT,
    hire_date        TEXT,
    employee_id      TEXT,
    days_to_hire     INTEGER
);

CREATE TABLE fact_attendance (
    employee_id  TEXT NOT NULL REFERENCES dim_employee(employee_id),
    month_end    TEXT NOT NULL REFERENCES dim_date(date),
    working_days INTEGER NOT NULL,
    absence_days INTEGER,                     -- NULL when missing or impossible
    leave_days   INTEGER NOT NULL,
    PRIMARY KEY (employee_id, month_end)
);

CREATE TABLE fact_performance (
    employee_id            TEXT NOT NULL REFERENCES dim_employee(employee_id),
    review_year            INTEGER NOT NULL,
    review_date            TEXT NOT NULL,
    rating                 INTEGER,
    target_achievement_pct REAL NOT NULL,
    training_hours         INTEGER NOT NULL,
    PRIMARY KEY (employee_id, review_year)
);
