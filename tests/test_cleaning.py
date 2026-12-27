"""Cleaning rules on a tiny hand-made dataset whose answers can be checked by eye."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from load_db import build  # noqa: E402
from run_queries import run_all  # noqa: E402

FILES = {
    "departments": ["department_id,department", "1,Sales", "2,Finance"],
    "locations": ["location_id,location,country,region", "1,London,United Kingdom,Europe", "0,Unknown,Unknown,Unknown"],
    "employees": ["employee_id,age,gender,department,location,hire_date",
                  "E1,30,Female,Sales,London,2022-01-10",
                  "E1,30,Female,Sales,London,2022-01-10",        # duplicate
                  "E2,190,,  SALES ,,05/03/2023",                # bad age, blank gender/location, dd/mm date
                  "E3,45,Male,finance,London,2024-13-45",        # impossible date -> dropped
                  "E4,52,Male,Finance,London,2024-02-30",        # impossible date -> dropped
                  "E5,24,Male,Finance,London,"],                 # missing date -> dropped
    "attrition": ["employee_id,resignation_date,exit_date,exit_reason,exit_type",
                  "E2,2024-05-01,15/06/2024,Compensation,Voluntary",
                  "E2,2024-05-01,15/06/2024,Compensation,Voluntary"],
    "recruitment": ["application_id,department,source,application_date,interview_date,offer_date,hire_date,employee_id",
                    "A1,sales,LINKEDIN,2023-02-01,2023-02-10,2023-02-20,2023-03-05,E2",
                    "A2,Sales,LinkedIn,2023-02-02,2023-02-11,,,",
                    "A3,Sales,LinkedIn,2023-02-03,,,,"],
    "attendance_2023": ["employee_id,month_end,working_days,absence_days,leave_days",
                        "E1,2023-03-31,20,2,1", "E1,2023-03-31,20,2,1", "E2,2023-03-31,20,99,0"],
    "attendance_2024": ["employee_id,month_end,working_days,absence_days,leave_days", "E1,2024-03-31,20,,0"],
}
SHEETS = {
    "performance": pd.DataFrame([["E1", "2023", "2023-12-01", "4", "100", "10"], ["E2", "2023", "2023-12-01", "", "80", "5"]],
                                columns=["employee_id", "review_year", "review_date", "rating", "target_achievement_pct", "training_hours"]),
    "salary": pd.DataFrame([["E1", "2022-04-01", "B2", "50000", "0"], ["E1", "2023-04-01", "B2", "52000", "4"],
                            ["E1", "2024-04-01", "B2", "54000", "3.8"], ["E1", "2025-04-01", "B3", "66000", "22.2"],
                            ["E1", "2026-04-01", "B3", "68000", "3"], ["E2", "2023-03-05", "B1", "40000", "0"],
                            ["E2", "2023-04-01", "B1", "41000", "2.5"], ["E2", "2024-04-01", "B1", "42000", "2.4"]],
                           columns=["employee_id", "effective_date", "salary_band", "annual_salary", "increment_pct"]),
}
OPM = {
    "employment": ["file_month,snapshot_yyyymm,age_bracket,length_of_service_years,annualized_adjusted_basic_pay,occupational_group,duty_station_state",
                   "202501,202501,25-29,1.0,REDACTED,A,DC", "202501,202501,25-29,1.0,REDACTED,A,DC"],
    "accessions": ["file_month,personnel_action_effective_date_yyyymm,accession_category,age_bracket,occupational_group"],
    "separations": ["file_month,personnel_action_effective_date_yyyymm,separation_category,drp_indicator,age_bracket,length_of_service_years,occupational_group",
                    "202501,202412,QUIT,N,25-29,1.0,A", "202501,202501,QUIT,Y,25-29,1.0,A"],
}


def make_folder(tmp_path: Path, files: dict, sheets: dict, opm: dict) -> tuple[Path, Path]:
    synthetic, real = tmp_path / "synthetic", tmp_path / "real"
    synthetic.mkdir()
    real.mkdir()
    for name, lines in files.items():
        (synthetic / f"{name}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, frame in sheets.items():
        frame.to_excel(synthetic / f"{name}.xlsx", index=False, sheet_name=name)
    for name, lines in opm.items():
        pd.DataFrame([x.split(",") for x in lines[1:]], columns=lines[0].split(",")).to_csv(
            real / f"opm_sba_{name}.csv.gz", index=False, compression="gzip")
    return synthetic, real


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("tiny")
    synthetic, real = make_folder(tmp, FILES, SHEETS, OPM)
    return build(tmp / "tiny.db", synthetic, real)


def one(db, sql):
    return db.execute(sql).fetchone()[0]


def test_duplicates_and_unusable_dates_removed(db):
    assert [r[0] for r in db.execute("SELECT employee_id FROM dim_employee ORDER BY 1")] == ["E1", "E2"]


def test_messy_values_standardised(db):
    row = db.execute("SELECT age, gender, department_id, location_id, hire_date, exit_date "
                     "FROM dim_employee WHERE employee_id='E2'").fetchone()
    assert row == (None, "Not recorded", 1, 0, "2023-03-05", "2024-06-15")


def test_month_end_headcount_and_salary(db):
    # May 2024: both employed. June 2024: E2 left on the 15th.
    assert one(db, "SELECT COUNT(*) FROM fact_headcount WHERE month_end='2024-05-31'") == 2
    assert one(db, "SELECT COUNT(*) FROM fact_headcount WHERE month_end='2024-06-30'") == 1
    assert one(db, "SELECT SUM(annual_salary) FROM fact_headcount WHERE month_end='2024-05-31'") == 96000
    assert one(db, "SELECT annual_salary FROM fact_headcount WHERE month_end='2024-03-31' AND employee_id='E1'") == 52000


def test_impossible_and_missing_absence_excluded(db):
    assert one(db, "SELECT COUNT(*) FROM fact_attendance") == 3
    assert one(db, "SELECT COUNT(absence_days) FROM fact_attendance") == 1
    assert one(db, "SELECT SUM(absence_days)*1.0/SUM(CASE WHEN absence_days IS NOT NULL THEN working_days END) "
                   "FROM fact_attendance") == pytest.approx(0.1)


def test_recruitment_known_answers(db):
    row = db.execute("SELECT COUNT(*), COUNT(interview_date), COUNT(hire_date), MAX(days_to_hire), "
                     "COUNT(DISTINCT source) FROM fact_application").fetchone()
    assert row == (3, 2, 1, 32, 1)


def test_real_rows_are_never_deduplicated(db):
    assert one(db, "SELECT COUNT(*) FROM real_headcount") == 2
    assert one(db, "SELECT COUNT(pay) FROM real_headcount") == 0          # REDACTED -> NULL
    assert one(db, "SELECT COUNT(*) FROM real_separation") == 1            # Dec 2024 is outside the window


def test_empty_data_gives_empty_results_not_errors(tmp_path):
    files = {k: v[:1] for k, v in FILES.items()}
    sheets = {k: v.iloc[0:0] for k, v in SHEETS.items()}
    opm = {k: v[:1] for k, v in OPM.items()}
    synthetic, real = make_folder(tmp_path, files, sheets, opm)
    results = run_all(build(tmp_path / "empty.db", synthetic, real))
    assert results["recruitment_by_source"].empty
    assert results["attrition_by_department"].empty


def test_division_by_zero_returns_null(db):
    assert one(db, "SELECT 1.0 * COUNT(hire_date) / NULLIF(COUNT(interview_date), 0) "
                   "FROM fact_application WHERE source = 'Nobody'") is None


def test_missing_files_raise_a_clear_error(tmp_path):
    (tmp_path / "synthetic").mkdir()
    with pytest.raises(FileNotFoundError):
        build(tmp_path / "x.db", tmp_path / "synthetic", tmp_path)
