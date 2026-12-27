# Technical guide: Workforce Intelligence Dashboard

Every example below is copied from the project files. SYNTHETIC unless marked REAL. Sample results come from `reports/query_results.md` and `documentation/KPI_VERIFICATION.md`.

## Skills map

| Skill | Business question | Where |
|---|---|---|
| CTE, LAG, LEFT JOIN | Is attrition improving year on year? | `sql/analysis_queries.sql` annual_attrition |
| RANK, INNER and LEFT JOIN | Which departments lose most people? | attrition_by_department |
| ROW_NUMBER | Top three leaving reasons per department | top_reasons_by_department |
| DENSE_RANK, HAVING, NULLIF | Which recruitment source works best? | recruitment_by_source |
| Window SUM (running total) | How do exits build up in a year? | monthly_exits_running_total |
| CASE WHEN, subquery | Which departments rate above average? | department_performance |
| LEAD | Did leavers get smaller first pay rises? | first_increment_and_exit |
| Recursive CTE, date functions | Who was employed at each month-end? | `sql/cleaning.sql` |
| CALCULATE, REMOVEFILTERS, VAR | Headcount at the end of any period | measure Headcount |
| DIVIDE, DISTINCTCOUNT | Average headcount | measure Average Headcount |
| DATESINPERIOD, DATEADD, SAMEPERIODLASTYEAR, DATESYTD | Comparisons over time | folder Time comparison |
| RANKX, ALL | Department ranking and reason share | Attrition Rank, Share of Exits by Reason |
| SUMX, AVERAGEX, FILTER, CALCULATETABLE | Salary bill, tenure, early leavers | folder Workforce |
| SWITCH, SELECTEDVALUE | Let the reader choose the KPI | Selected KPI |
| USERELATIONSHIP | Hires by start date, not application date | Hires by Start Date |
| M functions and parameters | Load any file the same way | `expressions.tmdl` |
| Merge, append, conditional column | Attach lookups, stack yearly files, band ages | `src/build_pbip.py` |
| Star schema, marked date table | Slice every KPI by date and department | semantic model |

## SQL

### Year-on-year attrition

`sql/analysis_queries.sql`

```sql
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
```

**What it does:** Averages month-end headcount per year, counts exits, divides, and compares with the year before using LAG.

**Why this way:** Two CTEs keep headcount and exits at the same grain before joining, so rows are not multiplied.

**Sample result:** 2024: 17.37%, 2025: 16.66% (-0.71 points). 2026 is January to November.

### Department ranking

`sql/analysis_queries.sql`

```sql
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
```

**What it does:** Latest-12-month attrition per department, ranked.

**Why this way:** LEFT JOIN keeps a department with no leavers; dividing by size makes large and small departments comparable.

**Sample result:** 1st Customer Support 26.96%, 2nd Sales 22.46%, last Engineering 10.35%.

### Main leaving reasons

`sql/analysis_queries.sql`

```sql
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
```

**What it does:** Counts reasons per department and keeps the top three.

**Why this way:** ROW_NUMBER gives exactly three rows even when counts tie.

**Sample result:** Customer Support: Compensation 71, Better opportunity 63, Work-life balance 45.

### Recruitment sources

`sql/analysis_queries.sql`

```sql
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
```

**What it does:** Conversion and days to hire per source.

**Why this way:** HAVING drops sources too small to judge; NULLIF avoids division by zero.

**Sample result:** Referral 36.87% interview-to-hire and 24.2 days; Job Board 10.09% and 33.3 days.

### Month-end snapshot

`sql/cleaning.sql`

```sql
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
```

**What it does:** Creates one row per employee per month employed, with the salary in force that month.

**Why this way:** Headcount, salary and tenure for any period become simple filters.

**Sample result:** 87,023 rows.

### Real data by month (REAL)

`sql/analysis_queries.sql`

```sql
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
```

**What it does:** Headcount, hires and two kinds of separation per month.

**Why this way:** Deferred resignations are a separate column so they never blend into ordinary exits.

**Sample result:** September 2025: 1,180 deferred resignations and 140 other separations.

## DAX

### Headcount

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure Headcount =
		VAR LastMonth =
		    CALCULATE(MAX(Fact_Headcount[month_end]),
		        REMOVEFILTERS(Dim_Department), REMOVEFILTERS(Dim_Location),
		        REMOVEFILTERS(Dim_Employee), REMOVEFILTERS(Dim_TenureBand))
		RETURN
		    CALCULATE(COUNTROWS(Fact_Headcount), Fact_Headcount[month_end] = LastMonth)
```

**What it does:** Counts people on the last month-end of the selected period.

**Why this way:** Headcount is a stock, so months must not be added together. REMOVEFILTERS keeps the same month for every department.

**Sample result:** 2,012 at 30 November 2026.

### Rolling 12-month attrition

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Attrition Rate 12M' =
		VAR PeriodEnd = MAX(Dim_Date[Date])
		RETURN
		    CALCULATE([Attrition Rate], DATESINPERIOD(Dim_Date[Date], PeriodEnd, -12, MONTH))
```

**What it does:** Attrition over the 12 months ending on the last selected date.

**Why this way:** A fixed window stays comparable when the report is filtered to a part year.

**Sample result:** 17.2% to November 2026.

### Previous year

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Headcount PY' = CALCULATE([Headcount], SAMEPERIODLASTYEAR(Dim_Date[Date]))
```

**What it does:** The same measure shifted back one year.

**Why this way:** Needs a marked date table, which the model has.

**Sample result:** 1,928 against 2,012.

### Department rank

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Attrition Rank' =
		IF(HASONEVALUE(Dim_Department[department]),
		    RANKX(ALL(Dim_Department[department]), [Attrition Rate], , DESC))
```

**What it does:** Ranks departments by attrition.

**Why this way:** ALL removes the department filter so each row is ranked against the others; HASONEVALUE blanks the total.

**Sample result:** Customer Support = 1.

### KPI switch

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Selected KPI' =
		SWITCH(SELECTEDVALUE(KPI_Selector[KPI], "Headcount"),
		    "Headcount", [Headcount],
		    "New Hires", [New Hires],
		    "Exits", [Exits],
		    "Attrition Rate", [Attrition Rate],
		    "Average Salary", [Average Salary])
```

**What it does:** Returns whichever KPI the slicer picks.

**Why this way:** One chart answers five questions. A dynamic format string shows attrition as a percentage and the others as numbers.

**Sample result:** Headcount is the default.

### Real exits without deferred resignations (REAL)

`dashboard/WorkforceIntelligence.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Real Rate Excl Deferred' = DIVIDE([Real Other Separations], [Real Average Headcount])
```

**What it does:** Other separations divided by average headcount.

**Why this way:** Shows what exits look like without the one-off programme; it still includes the workforce reduction period.

**Sample result:** 24.1% for 2025.

## Power Query

### Reusable CSV loader

`dashboard/WorkforceIntelligence.SemanticModel/definition/expressions.tmdl`

```powerquery
(relativePath as text) as table =>
let
    File = File.Contents(DataFolder & "\" & relativePath),
    Unzipped = if Text.EndsWith(relativePath, ".gz") then Binary.Decompress(File, Compression.GZip) else File,
    Parsed = Csv.Document(Unzipped, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Parsed, [PromoteAllScalars = true])
in
    PromotedHeaders
```

**What it does:** Reads any CSV (or gzipped CSV) under the data folder.

**Why this way:** One place to change encoding or location; the folder is a parameter.

**Sample result:** Used by every CSV query.

### Date parsing

`dashboard/WorkforceIntelligence.SemanticModel/definition/expressions.tmdl`

```powerquery
(value as nullable text) as nullable date =>
let
    s = Text.Trim(if value = null then "" else value),
    Parts = if Text.Length(s) <> 10 then null
        else if Text.At(s, 4) = "-" then {Text.Range(s, 0, 4), Text.Range(s, 5, 2), Text.Range(s, 8, 2)}
        else if Text.At(s, 2) = "/" then {Text.Range(s, 6, 4), Text.Range(s, 3, 2), Text.Range(s, 0, 2)}
        else null,
    Result = if Parts = null then null
        else try #date(Number.From(Parts{0}), Number.From(Parts{1}), Number.From(Parts{2})) otherwise null
in
    Result
```

**What it does:** Accepts yyyy-mm-dd or dd/mm/yyyy and returns null otherwise.

**Why this way:** Explicit parsing does not depend on the computer's regional settings.

**Sample result:** '2024-13-45' becomes null and the employee is excluded.

### Employee cleaning and merges

`dashboard/WorkforceIntelligence.SemanticModel/definition/expressions.tmdl`

```powerquery
let
    Source = fnLoadCsv("raw\synthetic\employees.csv"),
    RemovedDuplicateRows = Table.Distinct(Source),
    OneRowPerEmployee = Table.Distinct(RemovedDuplicateRows, {"employee_id"}),
    ParsedHireDate = Table.TransformColumns(OneRowPerEmployee, {{"hire_date", fnParseDate, type date}}),
    RemovedUnusableHireDate = Table.SelectRows(ParsedHireDate, each [hire_date] <> null),
    FilledGender = Table.TransformColumns(RemovedUnusableHireDate, {{"gender", each if Text.Trim(_) = "" then "Not recorded" else Text.Trim(_), type text}}),
    FilledLocation = Table.TransformColumns(FilledGender, {{"location", each if Text.Trim(_) = "" then "Unknown" else Text.Trim(_), type text}}),
    ValidatedAge = Table.TransformColumns(FilledLocation, {{"age", each let a = try Number.FromText(_, "en-US") otherwise null in if a <> null and a >= 16 and a <= 75 then Int64.From(a) else null, Int64.Type}}),
    AddedMatchKey = Table.AddColumn(ValidatedAge, "match_key", each Text.Lower(Text.Trim([department])), type text),
    RemovedRawDepartment = Table.RemoveColumns(AddedMatchKey, {"department"}),
    MergedDepartment = Table.NestedJoin(RemovedRawDepartment, {"match_key"}, Table.Buffer(stgDepartments), {"match_key"}, "d", JoinKind.Inner),
    ExpandedDepartment = Table.ExpandTableColumn(MergedDepartment, "d", {"department_id", "department"}),
    MergedLocation = Table.NestedJoin(ExpandedDepartment, {"location"}, Table.Buffer(stgLocations), {"location"}, "l", JoinKind.Inner),
    ExpandedLocation = Table.ExpandTableColumn(MergedLocation, "l", {"location_id"}),
    MergedExits = Table.NestedJoin(ExpandedLocation, {"employee_id"}, Table.Buffer(stgExits), {"employee_id"}, "x", JoinKind.LeftOuter),
    ExpandedExits = Table.ExpandTableColumn(MergedExits, "x", {"exit_date", "resignation_date", "exit_reason", "exit_type"}),
    Buffered = Table.Buffer(ExpandedExits)
in
    Buffered
```

**What it does:** Removes duplicates, fixes text, validates age, merges department, location and exit records.

**Why this way:** Each step has a name that says what it does. Lookups are buffered before merging, which cut the load from minutes to seconds.

**Sample result:** 3,321 usable employees from 3,354 raw rows.

## Python (supporting role)

### Staging loader

`src/load_db.py`

```python
def build(db: Path = DB, synthetic: Path = SYNTHETIC, real: Path = REAL) -> sqlite3.Connection:
    """Create the database from scratch and return an open connection."""
    tables = staging_tables(synthetic, real)
    db.parent.mkdir(parents=True, exist_ok=True)
    db.unlink(missing_ok=True)
    connection = sqlite3.connect(db)
    connection.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    for name, frame in tables.items():
        frame.to_sql(name, connection, index=False)
    for name in ("stg_employees", "stg_attrition"):
        connection.execute(f"CREATE INDEX ix_{name} ON {name}(employee_id)")
    connection.executescript((ROOT / "sql" / "cleaning.sql").read_text(encoding="utf-8"))
    connection.commit()
    return connection
```

**What it does:** Creates the database and loads raw text.

**Why this way:** Cleaning stays in SQL so it can be read and compared with Power Query.

**Sample result:** Builds 10 clean tables.

### Independent check

`tests/independent.py`

```python
def salaries(day: date) -> list[float]:
    """Latest salary on or before `day` for everyone employed on that day."""
    table = world()["salary"]
    return [max((r for r in table[p["employee_id"]] if r[0] <= day), key=lambda r: r[0])[1] for p in active(day)]
```

**What it does:** Finds each active employee's latest salary with a plain loop.

**Why this way:** It does not reuse the pay-year join used by SQL and Power Query, so agreement means something.

**Sample result:** Average 79,674.55 in all three.
