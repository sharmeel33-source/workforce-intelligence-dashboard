"""The KPIs that are verified three ways: independent Python, SQL and DAX."""
from __future__ import annotations

from datetime import date

import independent as ind

END = date(2026, 11, 30)
Y25 = (date(2025, 1, 1), date(2025, 12, 31))
L12 = (date(2025, 12, 1), END)

D25 = "Dim_Date[Year] = 2025"
NOV26 = 'Dim_Date[YearMonth] = "2026-11"'


def between(column: str, window) -> str:
    return f"{column} BETWEEN '{window[0]}' AND '{window[1]}'"


def heads(where: str) -> str:
    return f"SELECT COUNT(*) FROM fact_headcount WHERE {where}"


def avg_heads(window) -> str:
    return f"(SELECT COUNT(*) * 1.0 / COUNT(DISTINCT month_end) FROM fact_headcount WHERE {between('month_end', window)})"


def exit_count(window, extra: str = "1=1") -> str:
    return f"(SELECT COUNT(*) FROM fact_exit WHERE {between('exit_date', window)} AND {extra})"


AT_END = "month_end = '2026-11-30'"
SALES = "Sales"

# (kpi, definition, expected from plain Python, SQL, DAX expression)
CASES = [
    ("Headcount 30 Nov 2026", "Employed at month end", lambda: ind.headcount(END),
     heads(AT_END), f"CALCULATE([Headcount], {NOV26})"),
    ("Headcount 31 Dec 2025", "Employed at month end", lambda: ind.headcount(Y25[1]),
     heads("month_end = '2025-12-31'"), f"CALCULATE([Headcount], {D25})"),
    ("New hires 2025", "Hire date in 2025", lambda: ind.hires(*Y25),
     f"SELECT COUNT(*) FROM dim_employee WHERE {between('hire_date', Y25)}", f"CALCULATE([New Hires], {D25})"),
    ("Exits 2025", "Exit date in 2025", lambda: len(ind.exits(*Y25)),
     f"SELECT {exit_count(Y25)}", f"CALCULATE([Exits], {D25})"),
    ("Average headcount 2025", "Mean of 12 month-end headcounts", lambda: ind.average_headcount(*Y25),
     f"SELECT {avg_heads(Y25)}", f"CALCULATE([Average Headcount], {D25})"),
    ("Attrition rate 2025", "Exits / average headcount", lambda: len(ind.exits(*Y25)) / ind.average_headcount(*Y25),
     f"SELECT {exit_count(Y25)} / {avg_heads(Y25)}", f"CALCULATE([Attrition Rate], {D25})"),
    ("Attrition rate 12 months to Nov 2026", "Rolling 12 months",
     lambda: len(ind.exits(*L12)) / ind.average_headcount(*L12),
     f"SELECT {exit_count(L12)} / {avg_heads(L12)}", "CALCULATE([Attrition Rate 12M], Dim_Date[Year] = 2026)"),
    ("Voluntary attrition 2025", "Voluntary exits / average headcount",
     lambda: len(ind.exits(*Y25, exit_type="Voluntary")) / ind.average_headcount(*Y25),
     f"""SELECT {exit_count(Y25, "exit_type = 'Voluntary'")} / {avg_heads(Y25)}""",
     f"CALCULATE([Voluntary Attrition Rate], {D25})"),
    ("Early leavers 2025", "Left with under one year of service",
     lambda: sum((p["exit_date"] - p["hire_date"]).days / 365.25 < 1 for p in ind.exits(*Y25)),
     f"SELECT {exit_count(Y25, 'tenure_years < 1')}", f"CALCULATE([Early Leavers], {D25})"),
    ("Sales attrition 2025", "Sales exits / Sales average headcount",
     lambda: len(ind.exits(*Y25, department=SALES)) / ind.average_headcount(*Y25, department=SALES),
     f"""SELECT (SELECT COUNT(*) FROM fact_exit x JOIN dim_employee e USING (employee_id)
          JOIN dim_department d USING (department_id)
          WHERE d.department = 'Sales' AND {between('x.exit_date', Y25)}) * 1.0 /
         (SELECT COUNT(*) / 12.0 FROM fact_headcount h JOIN dim_department d USING (department_id)
          WHERE d.department = 'Sales' AND {between('h.month_end', Y25)})""",
     f'CALCULATE([Attrition Rate], {D25}, Dim_Department[department] = "Sales")'),
    ("Average salary 30 Nov 2026", "Mean salary of employees at month end",
     lambda: sum(ind.salaries(END)) / len(ind.salaries(END)),
     f"SELECT AVG(annual_salary) FROM fact_headcount WHERE {AT_END}", f"CALCULATE([Average Salary], {NOV26})"),
    ("Salary bill 30 Nov 2026", "Sum of salaries at month end", lambda: sum(ind.salaries(END)),
     f"SELECT SUM(annual_salary) FROM fact_headcount WHERE {AT_END}", f"CALCULATE([Total Salary Cost], {NOV26})"),
    ("Female share 30 Nov 2026", "Female / headcount",
     lambda: ind.headcount(END, gender="Female") / ind.headcount(END),
     f"""SELECT AVG(e.gender = 'Female') FROM fact_headcount h JOIN dim_employee e USING (employee_id)
         WHERE h.{AT_END}""", f"CALCULATE([Female %], {NOV26})"),
    ("Average tenure 30 Nov 2026", "Mean years of service",
     lambda: sum((END - p["hire_date"]).days / 365.25 for p in ind.active(END)) / ind.headcount(END),
     f"SELECT AVG(tenure_years) FROM fact_headcount WHERE {AT_END}", f"CALCULATE([Average Tenure Years], {NOV26})"),
    ("Headcount previous year (2026 selected)", "Headcount at 30 Nov 2025",
     lambda: ind.headcount(date(2025, 11, 30)),
     heads("month_end = '2025-11-30'"), "CALCULATE([Headcount PY], Dim_Date[Year] = 2026)"),
    ("Exits year to date, June 2025", "Exits 1 Jan - 30 Jun 2025",
     lambda: len(ind.exits(date(2025, 1, 1), date(2025, 6, 30))),
     f"SELECT {exit_count((date(2025, 1, 1), date(2025, 6, 30)))}",
     'CALCULATE([Exits YTD], Dim_Date[YearMonth] = "2025-06")'),
    ("Exits change, March vs February 2025", "Month-over-month",
     lambda: len(ind.exits(date(2025, 3, 1), date(2025, 3, 31))) - len(ind.exits(date(2025, 2, 1), date(2025, 2, 28))),
     f"SELECT {exit_count((date(2025, 3, 1), date(2025, 3, 31)))} - {exit_count((date(2025, 2, 1), date(2025, 2, 28)))}",
     'CALCULATE([Exits MoM Change], Dim_Date[YearMonth] = "2025-03")'),
    ("Applications 2025", "Applications dated 2025", lambda: len(ind.applications(*Y25)),
     f"SELECT COUNT(*) FROM fact_application WHERE {between('application_date', Y25)}",
     f"CALCULATE([Applications], {D25})"),
    ("Interview-to-hire 2025", "Hired / interviewed", lambda: ind.interview_to_hire(*Y25),
     f"""SELECT COUNT(hire_date) * 1.0 / COUNT(interview_date) FROM fact_application
         WHERE {between('application_date', Y25)}""", f"CALCULATE([Interview to Hire %], {D25})"),
    ("Days to hire 2025", "Hire date - application date", lambda: ind.days_to_hire(*Y25),
     f"SELECT AVG(days_to_hire) FROM fact_application WHERE {between('application_date', Y25)}",
     f"CALCULATE([Avg Days to Hire], {D25})"),
    ("Average rating 2025", "Mean of rated reviews", lambda: sum(ind.ratings(*Y25)) / len(ind.ratings(*Y25)),
     f"SELECT AVG(rating) FROM fact_performance WHERE {between('review_date', Y25)}",
     f"CALCULATE([Average Rating], {D25})"),
    ("High performers 2025", "Rated 4-5 / rated reviews",
     lambda: sum(r >= 4 for r in ind.ratings(*Y25)) / len(ind.ratings(*Y25)),
     f"SELECT AVG(rating >= 4) FROM fact_performance WHERE rating IS NOT NULL AND {between('review_date', Y25)}",
     f"CALCULATE([High Performer %], {D25})"),
    ("Absence rate 2025", "Absence days / working days", lambda: ind.absence_rate(*Y25),
     f"""SELECT SUM(absence_days) * 1.0 / SUM(CASE WHEN absence_days IS NOT NULL THEN working_days END)
         FROM fact_attendance WHERE {between('month_end', Y25)}""", f"CALCULATE([Absence Rate], {D25})"),
    ("REAL headcount Oct 2026", "OPM snapshot rows", lambda: ind.real_headcount(202610),
     "SELECT COUNT(*) FROM real_headcount WHERE month = 202610",
     "CALCULATE([Real Headcount], Real_Month[month] = 202610)"),
    ("REAL deferred resignations", "drp_indicator = Y, Jan 2025 - Oct 2026",
     lambda: sum(r["drp_indicator"] == "Y" for r in ind.real_actions("separations", 202501, 202610)),
     "SELECT COUNT(*) FROM real_separation WHERE drp_indicator = 'Y'", "[Real Deferred Resignations]"),
    ("REAL other separations", "All other separations",
     lambda: sum(r["drp_indicator"] != "Y" for r in ind.real_actions("separations", 202501, 202610)),
     "SELECT COUNT(*) FROM real_separation WHERE drp_indicator <> 'Y'", "[Real Other Separations]"),
    ("REAL hires and transfers in", "Accession records", lambda: len(ind.real_actions("accessions", 202501, 202610)),
     "SELECT COUNT(*) FROM real_hire", "[Real Hires]"),
    ("REAL separation rate excl. deferred, 2025", "Other separations / average headcount",
     lambda: sum(r["drp_indicator"] != "Y" for r in ind.real_actions("separations", 202501, 202512))
     / ind.real_average_headcount(202501, 202512),
     """SELECT (SELECT COUNT(*) FROM real_separation WHERE drp_indicator <> 'Y' AND month / 100 = 2025) * 1.0 /
        (SELECT COUNT(*) / 12.0 FROM real_headcount WHERE month BETWEEN 202501 AND 202512)""",
     "CALCULATE([Real Rate Excl Deferred], Real_Month[year] = 2025)"),
    ("REAL average published pay, Oct 2026", "Redacted pay excluded", lambda: ind.real_pay(202610)[0],
     "SELECT AVG(pay) FROM real_headcount WHERE month = 202610",
     "CALCULATE([Real Average Pay], Real_Month[month] = 202610)"),
    ("REAL pay not published, Oct 2026", "Redacted / headcount", lambda: ind.real_pay(202610)[1],
     "SELECT AVG(pay IS NULL) FROM real_headcount WHERE month = 202610",
     "CALCULATE([Real Pay Not Published %], Real_Month[month] = 202610)"),
]
