"""Independent expected values, computed with plain Python loops.

SYNTHETIC values come from the simulation *truth* (before errors were injected),
minus the records cleaning is meant to drop. No SQL, Power Query or pandas
group-bys are reused, so agreement with SQL and DAX is a real check.
"""
from __future__ import annotations

import csv
import gzip
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate_data import make_raw, month_ends, simulate  # noqa: E402


@lru_cache(maxsize=1)
def world() -> dict:
    """Truth as lists of dicts, with unusable employees removed."""
    truth = simulate()
    _, errors = make_raw(truth)
    dropped = set(errors["invalid_hire_date_ids"])
    missing_gender = set(errors["missing_gender_ids"])
    people = [p for p in truth["employees"].to_dict("records") if p["employee_id"] not in dropped]
    for p in people:
        p["exit_date"] = p["exit_date"] if isinstance(p["exit_date"], date) else None
        if p["employee_id"] in missing_gender:
            p["gender"] = "Not recorded"
    salary: dict[str, list] = {}
    for row in truth["salary"].to_dict("records"):
        salary.setdefault(row["employee_id"], []).append((row["effective_date"], row["annual_salary"]))
    blank_absence = {tuple(k) for k in errors["blank_attendance_keys"]}
    blank_rating = {tuple(k) for k in errors["blank_rating_keys"]}
    attendance = [r for r in truth["attendance"].to_dict("records")
                  if r["employee_id"] not in dropped
                  and (r["employee_id"], str(r["month_end"])) not in blank_absence]
    reviews = [r for r in truth["performance"].to_dict("records") if r["employee_id"] not in dropped]
    for r in reviews:
        if (r["employee_id"], str(r["review_year"])) in blank_rating:
            r["rating"] = None
    return {"people": people, "salary": salary, "attendance": attendance, "reviews": reviews,
            "applications": truth["recruitment"].to_dict("records")}


def employed(person: dict, day: date) -> bool:
    return person["hire_date"] <= day and (person["exit_date"] is None or person["exit_date"] > day)


def active(day: date, **match) -> list[dict]:
    return [p for p in world()["people"] if employed(p, day) and all(p[k] == v for k, v in match.items())]


def headcount(day: date, **match) -> int:
    return len(active(day, **match))


def average_headcount(start: date, end: date, **match) -> float:
    ends = [d for d in month_ends() if start <= d <= end]
    return sum(headcount(d, **match) for d in ends) / len(ends)


def exits(start: date, end: date, **match) -> list[dict]:
    return [p for p in world()["people"] if p["exit_date"] and start <= p["exit_date"] <= end
            and all(p[k] == v for k, v in match.items())]


def hires(start: date, end: date) -> int:
    return sum(1 for p in world()["people"] if start <= p["hire_date"] <= end)


def salaries(day: date) -> list[float]:
    """Latest salary on or before `day` for everyone employed on that day."""
    table = world()["salary"]
    return [max((r for r in table[p["employee_id"]] if r[0] <= day), key=lambda r: r[0])[1] for p in active(day)]


def applications(start: date, end: date) -> list[dict]:
    return [a for a in world()["applications"] if start <= a["application_date"] <= end]


def is_set(value) -> bool:
    return value is not None and value == value


def interview_to_hire(start: date, end: date) -> float:
    rows = applications(start, end)
    return sum(is_set(a["hire_date"]) for a in rows) / sum(is_set(a["interview_date"]) for a in rows)


def days_to_hire(start: date, end: date) -> float:
    days = [(a["hire_date"] - a["application_date"]).days for a in applications(start, end) if is_set(a["hire_date"])]
    return sum(days) / len(days)


def ratings(start: date, end: date) -> list[int]:
    return [r["rating"] for r in world()["reviews"] if start <= r["review_date"] <= end and r["rating"] is not None]


def absence_rate(start: date, end: date) -> float:
    rows = [r for r in world()["attendance"] if start <= r["month_end"] <= end]
    return sum(r["absence_days"] for r in rows) / sum(r["working_days"] for r in rows)


# ------------------------------------------------------------------------ REAL
@lru_cache(maxsize=None)
def opm(dataset: str) -> tuple:
    path = ROOT / "data" / "processed" / "real" / f"opm_sba_{dataset}.csv.gz"
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return tuple(csv.DictReader(handle))


def real_headcount(month: int) -> int:
    return sum(1 for r in opm("employment") if int(r["snapshot_yyyymm"]) == month)


def real_actions(dataset: str, first: int, last: int) -> list[dict]:
    return [r for r in opm(dataset) if first <= int(r["personnel_action_effective_date_yyyymm"]) <= last]


def real_average_headcount(first: int, last: int) -> float:
    months = sorted({int(r["snapshot_yyyymm"]) for r in opm("employment") if first <= int(r["snapshot_yyyymm"]) <= last})
    return sum(real_headcount(m) for m in months) / len(months)


def real_pay(month: int) -> tuple[float, float]:
    """(average published pay, share not published) in one snapshot."""
    values = [r["annualized_adjusted_basic_pay"] for r in opm("employment") if int(r["snapshot_yyyymm"]) == month]
    published = [float(v) for v in values if v not in ("", "REDACTED")]
    return sum(published) / len(published), 1 - len(published) / len(values)
