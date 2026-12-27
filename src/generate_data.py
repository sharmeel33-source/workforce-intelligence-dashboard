"""SYNTHETIC DATA: simulate a fictional company's HR records (not real people).

A clean "truth" is simulated first, then deliberate errors are injected into the
raw files so that cleaning can be demonstrated. The seed is fixed, so the same
files and the same errors are produced every run.

Run:  python src/generate_data.py
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("generate_data")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "synthetic"
SEED = 42
START, END = date(2023, 1, 1), date(2026, 11, 30)

# department: (share of staff, monthly exit risk multiplier, base salary USD)
DEPARTMENTS = {
    "Engineering": (0.24, 0.85, 92000), "Sales": (0.18, 1.45, 68000),
    "Customer Support": (0.17, 1.55, 48000), "Operations": (0.17, 1.00, 58000),
    "Marketing": (0.09, 1.05, 70000), "Finance": (0.09, 0.70, 78000),
    "Human Resources": (0.06, 0.75, 64000),
}
# location: (country, region, share, pay multiplier)
LOCATIONS = {
    "London": ("United Kingdom", "Europe", 0.24, 1.10), "Dublin": ("Ireland", "Europe", 0.11, 1.02),
    "Toronto": ("Canada", "North America", 0.15, 1.04), "Austin": ("United States", "North America", 0.21, 1.15),
    "Dubai": ("United Arab Emirates", "Middle East", 0.11, 1.00), "Bengaluru": ("India", "Asia", 0.18, 0.62),
}
SOURCES = {"Referral": (0.20, 0.34), "LinkedIn": (0.27, 0.17), "Job Board": (0.24, 0.10),
           "Career Site": (0.14, 0.15), "Agency": (0.09, 0.24), "Campus": (0.06, 0.13)}
# source: (share of hires, chance an interviewed candidate is hired)
BANDS = [(0, "B1"), (50000, "B2"), (65000, "B3"), (80000, "B4"), (100000, "B5")]


def month_ends(start: date = START, end: date = END) -> list[date]:
    """Every month-end date between start and end."""
    return [d.date() for d in pd.date_range(start, end, freq="ME")]


def band_for(salary: float) -> str:
    """Salary band label for an annual salary."""
    return [name for floor, name in BANDS if salary >= floor][-1]


def choose(rng: np.random.Generator, table: dict, index: int) -> str:
    """Pick a key using the share stored at position `index` of each value."""
    keys = list(table)
    shares = np.array([table[k][index] for k in keys], dtype=float)
    return keys[rng.choice(len(keys), p=shares / shares.sum())]


def new_employee(rng: np.random.Generator, number: int, hired: date) -> dict:
    """One fictional employee."""
    department = choose(rng, DEPARTMENTS, 0)
    location = choose(rng, LOCATIONS, 2)
    salary = DEPARTMENTS[department][2] * LOCATIONS[location][3] * rng.lognormal(0, 0.16)
    return {
        "employee_id": f"E{number:05d}", "age": int(np.clip(rng.normal(34, 8.5), 19, 63)),
        "gender": str(rng.choice(["Female", "Male", "Non-binary"], p=[0.46, 0.52, 0.02])),
        "department": department, "location": location, "hire_date": hired,
        "exit_date": None, "resignation_date": None, "exit_reason": None, "exit_type": None,
        "skill": float(rng.normal(0, 1)), "salary": round(float(salary), -2),
    }


def exit_details(rng: np.random.Generator, person: dict, tenure_years: float) -> tuple[str, str]:
    """Reason and type of an exit; patterns differ by department, age and tenure."""
    weights = {"Better opportunity": 26, "Compensation": 18, "Career growth": 17,
               "Work-life balance": 13, "Relocation": 8, "Performance": 9,
               "Redundancy": 7, "Retirement": 0.2}
    if person["department"] in ("Sales", "Customer Support"):
        weights["Compensation"] += 12
        weights["Work-life balance"] += 8
    if tenure_years > 3:
        weights["Career growth"] += 12
    if person["skill"] < -0.8:
        weights["Performance"] += 25
    if person["age"] >= 55:
        weights["Retirement"] = 45
    reasons = list(weights)
    p = np.array([weights[r] for r in reasons], dtype=float)
    reason = str(rng.choice(reasons, p=p / p.sum()))
    kind = "Involuntary" if reason in ("Performance", "Redundancy") else "Voluntary"
    return reason, kind


def simulate(seed: int = SEED) -> dict[str, pd.DataFrame]:
    """Return the clean truth: employees, recruitment, attendance, performance, salary."""
    rng = np.random.default_rng(seed)
    people: list[dict] = []
    for i in range(1, 1681):
        hired = START - timedelta(days=int(rng.exponential(900)) + 1)
        people.append(new_employee(rng, i, max(hired, date(2012, 1, 1))))

    months = month_ends()
    for number, month_end in enumerate(months):
        month_start = month_end.replace(day=1)
        active = [p for p in people if p["exit_date"] is None and p["hire_date"] < month_start]
        for p in active:
            tenure = (month_end - p["hire_date"]).days / 365.25
            risk = 0.0115 * DEPARTMENTS[p["department"]][1]
            risk *= 1.7 if tenure < 1 else 1.0 if tenure < 3 else 0.7
            risk *= 1.25 if p["age"] < 28 else 1.0
            risk *= 1.4 if p["skill"] < -0.8 else 1.0
            risk *= 1.25 if month_end.month in (1, 4, 7) else 1.0
            if rng.random() < risk:
                leaving = month_start + timedelta(days=int(rng.integers(0, month_end.day)))
                p["exit_date"] = leaving
                p["resignation_date"] = leaving - timedelta(days=int(rng.integers(10, 45)))
                p["exit_reason"], p["exit_type"] = exit_details(rng, p, tenure)
        # Hire to replace leavers and grow slowly towards about 2,000 active staff.
        now_active = sum(1 for p in people if p["exit_date"] is None)
        target = 1690 + int(330 * (number + 1) / len(months))
        for _ in range(max(target - now_active, 0)):
            hired = month_start + timedelta(days=int(rng.integers(0, month_end.day)))
            people.append(new_employee(rng, len(people) + 1, hired))

    # Age is drawn independently of the hire date, so make sure nobody joined before 18.
    # Applied after the simulation: hires, exits and every other field are unaffected.
    for p in people:
        p["age"] = max(p["age"], int((months[-1] - p["hire_date"]).days / 365.25) + 19)

    return {
        "employees": pd.DataFrame(people),
        "recruitment": simulate_recruitment(rng, people),
        "attendance": simulate_attendance(rng, people, months),
        "performance": simulate_performance(rng, people),
        "salary": simulate_salary(rng, people),
    }


def simulate_recruitment(rng: np.random.Generator, people: list[dict]) -> pd.DataFrame:
    """One successful application per hire plus the unsuccessful ones around it."""
    rows: list[dict] = []
    for p in people:
        if p["hire_date"] < START:
            continue
        source = choose(rng, SOURCES, 0)
        lead = int(rng.integers(18, 40)) + (12 if source == "Agency" else 0) - (7 if source == "Referral" else 0)
        lead += 14 if p["department"] == "Engineering" else 0
        applied = p["hire_date"] - timedelta(days=lead)
        rows.append({"department": p["department"], "source": source, "application_date": applied,
                     "interview_date": applied + timedelta(days=max(lead // 3, 3)),
                     "offer_date": applied + timedelta(days=max(lead * 2 // 3, 5)),
                     "hire_date": p["hire_date"], "employee_id": p["employee_id"]})
        rejected_interviews = rng.poisson(1 / SOURCES[source][1] - 1)
        for k in range(rejected_interviews + rng.poisson(5)):
            when = applied + timedelta(days=int(rng.integers(-10, 8)))
            interviewed = k < rejected_interviews
            rows.append({"department": p["department"], "source": source, "application_date": when,
                         "interview_date": when + timedelta(days=int(rng.integers(5, 16))) if interviewed else None,
                         "offer_date": None, "hire_date": None, "employee_id": None})
    frame = pd.DataFrame(rows)
    frame.insert(0, "application_id", [f"A{i:06d}" for i in range(1, len(frame) + 1)])
    return frame


def simulate_attendance(rng: np.random.Generator, people: list[dict], months: list[date]) -> pd.DataFrame:
    """Monthly working, absence and leave days for everyone employed that month."""
    rows: list[tuple] = []
    for month_end in months:
        start = month_end.replace(day=1)
        working = int(np.busday_count(start, month_end + timedelta(days=1)))
        season = 1.35 if month_end.month in (12, 1, 2) else 1.0
        for p in people:
            if p["hire_date"] > month_end or (p["exit_date"] and p["exit_date"] < start):
                continue
            rate = 0.022 * season * (1.5 if p["department"] == "Customer Support" else 1.0)
            absence = min(int(rng.poisson(rate * working)), working)
            leave = min(int(rng.poisson(3.4 if month_end.month in (7, 8, 12) else 1.5)), working - absence)
            rows.append((p["employee_id"], month_end, working, absence, leave))
    return pd.DataFrame(rows, columns=["employee_id", "month_end", "working_days", "absence_days", "leave_days"])


def simulate_performance(rng: np.random.Generator, people: list[dict]) -> pd.DataFrame:
    """One review a year for staff employed on the review date."""
    rows: list[dict] = []
    for review in (date(2023, 12, 1), date(2024, 12, 2), date(2025, 12, 1), date(2026, 6, 15)):
        for p in people:
            if p["hire_date"] > review - timedelta(days=90) or (p["exit_date"] and p["exit_date"] <= review):
                continue
            rating = int(np.clip(round(3.2 + 0.75 * p["skill"] + rng.normal(0, 0.45)), 1, 5))
            training = max(int(rng.normal(22 if p["department"] == "Engineering" else 15, 7)), 0)
            target = round(float(np.clip(70 + rating * 8 + training * 0.15 + rng.normal(0, 7), 35, 140)), 1)
            rows.append({"employee_id": p["employee_id"], "review_year": review.year, "review_date": review,
                         "rating": rating, "target_achievement_pct": target, "training_hours": training})
    return pd.DataFrame(rows)


def simulate_salary(rng: np.random.Generator, people: list[dict]) -> pd.DataFrame:
    """Starting salary plus an increment every April while employed."""
    rows: list[dict] = []
    for p in people:
        salary = p["salary"]
        first = max(p["hire_date"], date(2022, 4, 1))
        rows.append({"employee_id": p["employee_id"], "effective_date": first,
                     "salary_band": band_for(salary), "annual_salary": salary, "increment_pct": 0.0})
        for year in range(first.year, END.year + 1):
            april = date(year, 4, 1)
            if april <= first or april > END or (p["exit_date"] and p["exit_date"] <= april):
                continue
            pct = round(float(np.clip(rng.normal(3.6 + 1.1 * p["skill"], 1.0), 0, 9)), 1)
            salary = round(salary * (1 + pct / 100), -2)
            rows.append({"employee_id": p["employee_id"], "effective_date": april,
                         "salary_band": band_for(salary), "annual_salary": salary, "increment_pct": pct})
    return pd.DataFrame(rows)


def _dmy(value: str) -> str:
    """2024-03-05 -> 05/03/2024 (a second date format found in messy exports)."""
    y, m, d = value.split("-")
    return f"{d}/{m}/{y}"


def make_raw(truth: dict[str, pd.DataFrame], seed: int = SEED) -> tuple[dict[str, pd.DataFrame], dict]:
    """Turn the truth into messy raw tables. Returns (tables, record of injected errors)."""
    rng = np.random.default_rng(seed + 1)

    def pick(frame: pd.DataFrame, n: int, pool: pd.Index | None = None) -> np.ndarray:
        return rng.choice(frame.index if pool is None else pool, size=n, replace=False)

    def with_duplicates(frame: pd.DataFrame, n: int) -> pd.DataFrame:
        return pd.concat([frame, frame.loc[pick(frame, n)]], ignore_index=True)

    def text(frame: pd.DataFrame) -> pd.DataFrame:
        """Everything as text, blank for missing - like a CSV export."""
        return frame.astype(object).map(lambda v: "" if v is None or v != v else str(v))

    people = truth["employees"]
    employees = text(people[["employee_id", "age", "gender", "department", "location", "hire_date"]])
    errors: dict = {}

    # Unusable hire dates: these people are removed by cleaning.
    bad_hire = pick(employees, 8, people.index[people.exit_date.isna()])
    employees.loc[bad_hire, "hire_date"] = "2024-13-45"
    errors["invalid_hire_date_ids"] = sorted(employees.loc[bad_hire, "employee_id"])
    good = employees.index.difference(bad_hire)
    for label, column, value, n in (("missing_gender", "gender", "", 40), ("missing_location", "location", "", 30),
                                    ("bad_age", "age", "190", 6)):
        rows = pick(employees, n, good)
        employees.loc[rows, column] = value
        errors[label + "_ids"] = sorted(employees.loc[rows, "employee_id"])
    rows = pick(employees, 60, good)
    employees.loc[rows, "department"] = [f"  {v.upper()} " if i % 2 else v.lower()
                                         for i, v in enumerate(employees.loc[rows, "department"])]
    rows = pick(employees, 35, good)
    employees.loc[rows, "hire_date"] = employees.loc[rows, "hire_date"].map(_dmy)

    leavers = people[people.exit_date.notna()]
    attrition = text(leavers[["employee_id", "resignation_date", "exit_date", "exit_reason", "exit_type"]]).reset_index(drop=True)
    rows = pick(attrition, 20)
    attrition.loc[rows, "exit_date"] = attrition.loc[rows, "exit_date"].map(_dmy)

    attendance = text(truth["attendance"])
    missing = pick(attendance, 40)
    attendance.loc[missing, "absence_days"] = ""
    too_high = pick(attendance, 15, attendance.index.difference(missing))
    attendance.loc[too_high, "absence_days"] = "99"
    errors["blank_attendance_keys"] = [list(k) for k in attendance.loc[
        np.concatenate([missing, too_high]), ["employee_id", "month_end"]].itertuples(index=False)]

    performance = text(truth["performance"])
    rows = pick(performance, 30)
    errors["blank_rating_keys"] = [list(k) for k in performance.loc[rows, ["employee_id", "review_year"]].itertuples(index=False)]
    performance.loc[rows, "rating"] = ""

    recruitment = text(truth["recruitment"])
    rows = pick(recruitment, 200)
    recruitment.loc[rows, "source"] = recruitment.loc[rows, "source"].str.upper()

    salary = text(truth["salary"])

    tables = {
        "employees": with_duplicates(employees, 25), "attrition": with_duplicates(attrition, 10),
        "attendance": with_duplicates(attendance, 50), "performance": with_duplicates(performance, 10),
        "recruitment": with_duplicates(recruitment, 20), "salary": with_duplicates(salary, 10),
    }
    errors["duplicate_rows"] = {"employees": 25, "attrition": 10, "attendance": 50,
                                "performance": 10, "recruitment": 20, "salary": 10}
    return tables, errors


def lookups() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Department and location reference tables."""
    departments = pd.DataFrame({"department_id": range(1, len(DEPARTMENTS) + 1), "department": list(DEPARTMENTS)})
    locations = pd.DataFrame([(i, name, v[0], v[1]) for i, (name, v) in enumerate(LOCATIONS.items(), 1)],
                             columns=["location_id", "location", "country", "region"])
    locations.loc[len(locations)] = [0, "Unknown", "Unknown", "Unknown"]
    return departments, locations


def write_raw(tables: dict[str, pd.DataFrame], out: Path = OUT) -> None:
    """Write CSV and Excel files. Attendance is one file per year (appended later)."""
    out.mkdir(parents=True, exist_ok=True)
    departments, locations = lookups()
    departments.to_csv(out / "departments.csv", index=False, lineterminator="\n")
    locations.to_csv(out / "locations.csv", index=False, lineterminator="\n")
    for name in ("employees", "attrition", "recruitment"):
        tables[name].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    for year, part in tables["attendance"].groupby(tables["attendance"].month_end.str[:4]):
        part.to_csv(out / f"attendance_{year}.csv", index=False, lineterminator="\n")
    for name in ("performance", "salary"):
        tables[name].to_excel(out / f"{name}.xlsx", index=False, sheet_name=name)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    truth = simulate()
    tables, _ = make_raw(truth)
    write_raw(tables)
    people = truth["employees"]
    log.info("Employees: %s (active %s, leavers %s)", len(people), people.exit_date.isna().sum(),
             people.exit_date.notna().sum())
    for name, table in tables.items():
        log.info("%-12s %7s raw rows", name, len(table))


if __name__ == "__main__":
    main()
