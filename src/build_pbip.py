"""Generate the Power BI project (dashboard/WorkforceIntelligence.pbip).

Power Query cleans the raw files with the same rules as sql/cleaning.sql.

Run:  python src/build_pbip.py [--data-folder "C:\\path\\to\\repo\\data"]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pbip import (Page, Table, card, slicer, text, theme, typed, visual, write_model, write_project,
                  write_report)

ROOT = Path(__file__).resolve().parents[1]
NAME = "WorkforceIntelligence"
PLACEHOLDER = r"C:\workforce-intelligence-dashboard\data"
SYN = r"raw\synthetic" + "\\"
OPM = r"processed\real\opm_sba_"


# --------------------------------------------------------------- Power Query helpers
def expressions(data_folder: str) -> dict[str, str]:
    """Parameters, reusable M functions and staging queries (not loaded to the model)."""
    meta = 'meta [IsParameterQuery=true, Type="{0}", IsParameterQueryRequired=true]'
    return {
        "DataFolder": f'"{data_folder}" ' + meta.format("Text"),
        "StartDate": "#date(2023, 1, 1) " + meta.format("Date"),
        "EndDate": "#date(2026, 11, 30) " + meta.format("Date"),
        "fnLoadCsv": '''
            (relativePath as text) as table =>
            let
                File = File.Contents(DataFolder & "\\" & relativePath),
                Unzipped = if Text.EndsWith(relativePath, ".gz") then Binary.Decompress(File, Compression.GZip) else File,
                Parsed = Csv.Document(Unzipped, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
                PromotedHeaders = Table.PromoteHeaders(Parsed, [PromoteAllScalars = true])
            in
                PromotedHeaders''',
        "fnLoadExcel": '''
            (relativePath as text, sheetName as text) as table =>
            let
                Workbook = Excel.Workbook(File.Contents(DataFolder & "\\" & relativePath), null, true),
                Sheet = Workbook{[Item = sheetName, Kind = "Sheet"]}[Data],
                PromotedHeaders = Table.PromoteHeaders(Sheet, [PromoteAllScalars = true]),
                AsText = Table.TransformColumns(PromotedHeaders, {}, each if _ = null then "" else Text.From(_, "en-US"))
            in
                AsText''',
        "fnParseDate": '''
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
                Result''',
        "fnTenureBand": '''
            (years as number) as text =>
                if years < 1 then "0-1 years"
                else if years < 3 then "1-3 years"
                else if years < 5 then "3-5 years"
                else if years < 10 then "5-10 years"
                else "10+ years"''',
        "stgDepartments": '''
            let
                Source = fnLoadCsv("raw\\synthetic\\departments.csv"),
                Typed = Table.TransformColumnTypes(Source, {{"department_id", Int64.Type}, {"department", type text}}, "en-US"),
                AddedMatchKey = Table.AddColumn(Typed, "match_key", each Text.Lower(Text.Trim([department])), type text)
            in
                AddedMatchKey''',
        "stgLocations": '''
            let
                Source = fnLoadCsv("raw\\synthetic\\locations.csv"),
                Typed = Table.TransformColumnTypes(Source, {{"location_id", Int64.Type}, {"location", type text}, {"country", type text}, {"region", type text}}, "en-US")
            in
                Typed''',
        "stgExits": '''
            let
                Source = fnLoadCsv("raw\\synthetic\\attrition.csv"),
                RemovedDuplicateRows = Table.Distinct(Source),
                ParsedExitDate = Table.TransformColumns(RemovedDuplicateRows, {{"exit_date", fnParseDate, type date}, {"resignation_date", fnParseDate, type date}})
            in
                ParsedExitDate''',
        "stgEmployees": '''
            let
                Source = fnLoadCsv("raw\\synthetic\\employees.csv"),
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
                Buffered''',
        "stgSalary": '''
            let
                Source = fnLoadExcel("raw\\synthetic\\salary.xlsx", "salary"),
                RemovedDuplicateRows = Table.Distinct(Source),
                Typed = Table.TransformColumnTypes(RemovedDuplicateRows, {{"annual_salary", type number}, {"increment_pct", type number}}, "en-US"),
                ParsedDate = Table.TransformColumns(Typed, {{"effective_date", fnParseDate, type date}}),
                AddedPayYear = Table.AddColumn(ParsedDate, "pay_year", each Date.Year([effective_date]) - (if Date.Month([effective_date]) < 4 then 1 else 0), Int64.Type),
                MergedEmployees = Table.NestedJoin(AddedPayYear, {"employee_id"}, Table.Buffer(stgEmployees), {"employee_id"}, "e", JoinKind.Inner),
                ExpandedEmployees = Table.ExpandTableColumn(MergedEmployees, "e", {"department_id"}),
                Buffered = Table.Buffer(ExpandedEmployees)
            in
                Buffered''',
    }


def tables() -> list[Table]:
    """All model tables: synthetic star schema first, then the REAL tables."""
    out: list[Table] = []

    def add(name, columns, m_steps, final, description, **kwargs):
        """Wrap steps in let/in and finish by selecting and typing the model columns."""
        names = ", ".join(f'"{c[0]}"' for c in columns)
        m = (f"let\n{m_steps},\n    Selected = Table.SelectColumns({final}, {{{names}}}),\n"
             f"    Typed = {typed('Selected', columns)}\nin\n    Typed")
        out.append(Table(name, columns, m, description, **kwargs))

    add("Dim_Date", [("Date", "date"), ("Year", "int"), ("MonthNo", "int"), ("Month", "text", "MonthNo"),
                     ("YearMonth", "text"), ("Quarter", "text")],
        '''    Days = List.Dates(StartDate, Duration.Days(EndDate - StartDate) + 1, #duration(1, 0, 0, 0)),
    AsTable = Table.FromList(Days, Splitter.SplitByNothing(), {"Date"}),
    AddedYear = Table.AddColumn(AsTable, "Year", each Date.Year([Date])),
    AddedMonthNo = Table.AddColumn(AddedYear, "MonthNo", each Date.Month([Date])),
    AddedMonth = Table.AddColumn(AddedMonthNo, "Month", each Date.ToText([Date], "MMM", "en-US")),
    AddedYearMonth = Table.AddColumn(AddedMonth, "YearMonth", each Date.ToText([Date], "yyyy-MM", "en-US")),
    AddedQuarter = Table.AddColumn(AddedYearMonth, "Quarter", each "Q" & Text.From(Date.QuarterOfYear([Date])))''',
        "AddedQuarter", "SYNTHETIC. Marked date table.", date_table="Date")

    add("Dim_Department", [("department_id", "int"), ("department", "text")],
        "    Source = stgDepartments", "Source", "SYNTHETIC. Departments.")
    add("Dim_Location", [("location_id", "int"), ("location", "text"), ("country", "text"), ("region", "text")],
        "    Source = stgLocations", "Source", "SYNTHETIC. Office locations.")
    add("Dim_TenureBand", [("tenure_band", "text", "band_order"), ("band_order", "int")],
        '''    Source = #table({"tenure_band", "band_order"}, {{"0-1 years", 1}, {"1-3 years", 2}, {"3-5 years", 3}, {"5-10 years", 4}, {"10+ years", 5}})''',
        "Source", "SYNTHETIC. Length-of-service bands.")

    add("Dim_Employee", [("employee_id", "text"), ("age", "int"), ("age_band", "text", "age_order"),
                         ("age_order", "int"), ("gender", "text"), ("department", "text"),
                         ("location", "text"), ("hire_date", "date"), ("exit_date", "date"),
                         ("status", "text"), ("exit_reason", "text")],
        '''    Source = stgEmployees,
    AddedAgeBand = Table.AddColumn(Source, "age_band", each if [age] = null then "Unknown" else if [age] < 25 then "Under 25" else if [age] < 35 then "25-34" else if [age] < 45 then "35-44" else if [age] < 55 then "45-54" else "55+"),
    AddedAgeOrder = Table.AddColumn(AddedAgeBand, "age_order", each if [age] = null then 6 else if [age] < 25 then 1 else if [age] < 35 then 2 else if [age] < 45 then 3 else if [age] < 55 then 4 else 5),
    AddedStatus = Table.AddColumn(AddedAgeOrder, "status", each if [exit_date] = null then "Active" else "Left")''',
        "AddedStatus", "SYNTHETIC. One row per employee.")

    add("Fact_Headcount", [("month_end", "date"), ("employee_id", "text"), ("department_id", "int"),
                           ("location_id", "int"), ("annual_salary", "num"), ("tenure_years", "num"),
                           ("tenure_band", "text")],
        '''    MonthEnds = List.Buffer(List.Select(List.Transform({0 .. 12 * (Date.Year(EndDate) - Date.Year(StartDate)) + Date.Month(EndDate) - Date.Month(StartDate)}, each Date.EndOfMonth(Date.AddMonths(StartDate, _))), each _ <= EndDate)),
    Employees = Table.SelectColumns(stgEmployees, {"employee_id", "department_id", "location_id", "hire_date", "exit_date"}),
    AddedMonths = Table.AddColumn(Employees, "month_end", (e) => List.Select(MonthEnds, each _ >= e[hire_date] and (e[exit_date] = null or e[exit_date] > _))),
    ExpandedMonths = Table.ExpandListColumn(AddedMonths, "month_end"),
    RemovedNoMonth = Table.SelectRows(ExpandedMonths, each [month_end] <> null),
    AddedPayYear = Table.AddColumn(RemovedNoMonth, "pay_year", each Date.Year([month_end]) - (if Date.Month([month_end]) < 4 then 1 else 0), Int64.Type),
    MergedSalary = Table.NestedJoin(AddedPayYear, {"employee_id", "pay_year"}, Table.Buffer(stgSalary), {"employee_id", "pay_year"}, "s", JoinKind.Inner),
    ExpandedSalary = Table.ExpandTableColumn(MergedSalary, "s", {"annual_salary"}),
    AddedTenure = Table.AddColumn(ExpandedSalary, "tenure_years", each Duration.Days([month_end] - [hire_date]) / 365.25, type number),
    AddedTenureBand = Table.AddColumn(AddedTenure, "tenure_band", each fnTenureBand([tenure_years]), type text)''',
        "AddedTenureBand", "SYNTHETIC. Month-end snapshot: one row per employee per month employed.")

    add("Fact_Exit", [("employee_id", "text"), ("exit_date", "date"), ("department_id", "int"),
                      ("location_id", "int"), ("exit_reason", "text"), ("exit_type", "text"),
                      ("tenure_years", "num"), ("tenure_band", "text")],
        '''    Leavers = Table.SelectRows(stgEmployees, each [exit_date] <> null),
    AddedTenure = Table.AddColumn(Leavers, "tenure_years", each Duration.Days([exit_date] - [hire_date]) / 365.25, type number),
    AddedTenureBand = Table.AddColumn(AddedTenure, "tenure_band", each fnTenureBand([tenure_years]), type text)''',
        "AddedTenureBand", "SYNTHETIC. One row per exit.")

    add("Fact_Hire", [("employee_id", "text"), ("hire_date", "date"), ("department_id", "int"), ("location_id", "int")],
        "    Hires = Table.SelectRows(stgEmployees, each [hire_date] >= StartDate and [hire_date] <= EndDate)",
        "Hires", "SYNTHETIC. One row per hire since the start date.")

    add("Fact_Application", [("application_id", "text"), ("department_id", "int"), ("source", "text"),
                             ("application_date", "date"), ("interview_date", "date"), ("offer_date", "date"),
                             ("hire_date", "date"), ("days_to_hire", "int")],
        '''    Source = fnLoadCsv("raw\\synthetic\\recruitment.csv"),
    RemovedDuplicateRows = Table.Distinct(Source),
    SourceNames = [linkedin = "LinkedIn", referral = "Referral", #"job board" = "Job Board", #"career site" = "Career Site", agency = "Agency", campus = "Campus"],
    StandardisedSource = Table.TransformColumns(RemovedDuplicateRows, {{"source", each Record.FieldOrDefault(SourceNames, Text.Lower(Text.Trim(_)), "Other"), type text}}),
    ParsedDates = Table.TransformColumns(StandardisedSource, {{"application_date", fnParseDate, type date}, {"interview_date", fnParseDate, type date}, {"offer_date", fnParseDate, type date}, {"hire_date", fnParseDate, type date}}),
    AddedMatchKey = Table.AddColumn(ParsedDates, "match_key", each Text.Lower(Text.Trim([department])), type text),
    MergedDepartment = Table.NestedJoin(AddedMatchKey, {"match_key"}, Table.Buffer(stgDepartments), {"match_key"}, "d", JoinKind.Inner),
    ExpandedDepartment = Table.ExpandTableColumn(MergedDepartment, "d", {"department_id"}),
    AddedDaysToHire = Table.AddColumn(ExpandedDepartment, "days_to_hire", each if [hire_date] = null then null else Duration.Days([hire_date] - [application_date]), Int64.Type)''',
        "AddedDaysToHire", "SYNTHETIC. One row per job application.")

    add("Fact_Attendance", [("employee_id", "text"), ("month_end", "date"), ("department_id", "int"),
                            ("location_id", "int"), ("working_days", "int"), ("absence_days", "int"), ("leave_days", "int")],
        '''    Years = {Date.Year(StartDate) .. Date.Year(EndDate)},
    AppendedYears = Table.Combine(List.Transform(Years, each fnLoadCsv("raw\\synthetic\\attendance_" & Text.From(_) & ".csv"))),
    RemovedDuplicateRows = Table.Distinct(AppendedYears),
    ParsedDate = Table.TransformColumns(RemovedDuplicateRows, {{"month_end", fnParseDate, type date}}),
    Numbers = Table.TransformColumns(ParsedDate, {{"working_days", each Number.FromText(_, "en-US")}, {"absence_days", each Number.FromText(_, "en-US")}, {"leave_days", each Number.FromText(_, "en-US")}}),
    BlankedImpossibleAbsence = Table.ReplaceValue(Numbers, each [absence_days], each if [absence_days] <> null and [absence_days] > [working_days] then null else [absence_days], Replacer.ReplaceValue, {"absence_days"}),
    MergedEmployees = Table.NestedJoin(BlankedImpossibleAbsence, {"employee_id"}, Table.Buffer(stgEmployees), {"employee_id"}, "e", JoinKind.Inner),
    ExpandedEmployees = Table.ExpandTableColumn(MergedEmployees, "e", {"department_id", "location_id"})''',
        "ExpandedEmployees", "SYNTHETIC. Monthly attendance per employee (yearly files appended).")

    add("Fact_Performance", [("employee_id", "text"), ("review_date", "date"), ("department_id", "int"),
                             ("location_id", "int"), ("rating", "int"), ("target_achievement_pct", "num"),
                             ("training_hours", "int")],
        '''    Source = fnLoadExcel("raw\\synthetic\\performance.xlsx", "performance"),
    RemovedDuplicateRows = Table.Distinct(Source),
    ParsedDate = Table.TransformColumns(RemovedDuplicateRows, {{"review_date", fnParseDate, type date}}),
    Numbers = Table.TransformColumns(ParsedDate, {{"rating", each Number.FromText(_, "en-US")}, {"target_achievement_pct", each Number.FromText(_, "en-US")}, {"training_hours", each Number.FromText(_, "en-US")}}),
    MergedEmployees = Table.NestedJoin(Numbers, {"employee_id"}, Table.Buffer(stgEmployees), {"employee_id"}, "e", JoinKind.Inner),
    ExpandedEmployees = Table.ExpandTableColumn(MergedEmployees, "e", {"department_id", "location_id"})''',
        "ExpandedEmployees", "SYNTHETIC. Annual performance reviews.")

    add("Fact_Salary", [("employee_id", "text"), ("effective_date", "date"), ("department_id", "int"),
                        ("salary_band", "text"), ("annual_salary", "num"), ("increment_pct", "num")],
        "    Source = stgSalary", "Source", "SYNTHETIC. Starting salaries and April increments.")

    add("KPI_Selector", [("KPI", "text", "kpi_order"), ("kpi_order", "int")],
        '''    Source = #table({"KPI", "kpi_order"}, {{"Headcount", 1}, {"New Hires", 2}, {"Exits", 3}, {"Attrition Rate", 4}, {"Average Salary", 5}})''',
        "Source", "Disconnected table that drives the KPI switch.")

    # ------------------------------------------------------------------ REAL (OPM)
    add("Real_Month", [("month", "int"), ("month_label", "text"), ("year", "int")],
        f'''    Source = fnLoadCsv("{OPM}employment.csv.gz"),
    Months = Table.Distinct(Table.SelectColumns(Source, {{"snapshot_yyyymm"}})),
    Renamed = Table.RenameColumns(Months, {{{{"snapshot_yyyymm", "month"}}}}),
    AddedLabel = Table.AddColumn(Renamed, "month_label", each Text.Start([month], 4) & "-" & Text.End([month], 2)),
    AddedYear = Table.AddColumn(AddedLabel, "year", each Text.Start([month], 4)),
    Sorted = Table.Sort(AddedYear, {{{{"month", Order.Ascending}}}})''',
        "Sorted", "REAL OPM. Snapshot months (Dec 2024 is the opening balance).")

    real_prep = '''    BlankedRedactedPay = Table.ReplaceValue(Source, "REDACTED", "", Replacer.ReplaceValue, {"annualized_adjusted_basic_pay"}),
    Renamed = Table.RenameColumns(BlankedRedactedPay, {{"annualized_adjusted_basic_pay", "pay"}, {"length_of_service_years", "service_years"}}),
    NumberColumns = Table.TransformColumns(Renamed, {{"pay", each Number.FromText(_, "en-US")}, {"service_years", each Number.FromText(_, "en-US")}}),
    AgeOrder = Table.AddColumn(NumberColumns, "age_order", each if [age_bracket] = "LESS THAN 20" then 0 else try Number.FromText(Text.Start([age_bracket], 2)) otherwise 99),
    ServiceBand = Table.AddColumn(AgeOrder, "service_band", each if [service_years] = null then "Unknown" else fnTenureBand([service_years])),
    ServiceOrder = Table.AddColumn(ServiceBand, "service_order", each if [service_years] = null then 9 else if [service_years] < 1 then 1 else if [service_years] < 3 then 2 else if [service_years] < 5 then 3 else if [service_years] < 10 then 4 else 5)'''

    add("Real_Headcount", [("month", "int"), ("age_bracket", "text", "age_order"), ("age_order", "int"),
                           ("service_band", "text", "service_order"), ("service_order", "int"), ("service_years", "num"), ("pay", "num"),
                           ("occupational_group", "text"), ("duty_station_state", "text")],
        f'''    Source0 = fnLoadCsv("{OPM}employment.csv.gz"),
    Source = Table.RenameColumns(Source0, {{{{"snapshot_yyyymm", "month"}}}}),
''' + real_prep, "ServiceOrder", "REAL OPM. One row per employee per monthly snapshot.")

    for table_name, file, extra, description in (
            ("Real_Hire", "accessions", [("accession_category", "text")], "REAL OPM. One row per hire or transfer in."),
            ("Real_Separation", "separations", [("separation_category", "text"), ("exit_group", "text")],
             "REAL OPM. One row per separation; deferred resignations flagged by drp_indicator.")):
        group = ('\n    ,ExitGroup = Table.AddColumn(ServiceOrder, "exit_group", each if [drp_indicator] = "Y" '
                 'then "Deferred resignation" else "Other separation")') if file == "separations" else ""
        add(table_name, [("month", "int"), *extra, ("age_bracket", "text", "age_order"), ("age_order", "int"),
                         ("service_band", "text"), ("occupational_group", "text")],
            f'''    Source0 = fnLoadCsv("{OPM}{file}.csv.gz"),
    Renamed0 = Table.RenameColumns(Source0, {{{{"personnel_action_effective_date_yyyymm", "month"}}}}),
    Source = Table.SelectRows(Renamed0, each Number.FromText([month]) >= 202501),
''' + real_prep + group, "ExitGroup" if group else "ServiceOrder", description)

    out.append(Table("_Measures", [("placeholder", "text")],
                     'let\n    Source = #table(type table [placeholder = text], {})\nin\n    Source',
                     "All measures, grouped in display folders.", measures=measures()))
    return out


# ------------------------------------------------------------------------- measures
def measures() -> list[tuple]:
    """(name, DAX, format, display folder, description)."""
    last_month = '''VAR LastMonth =
    CALCULATE(MAX(Fact_Headcount[month_end]),
        REMOVEFILTERS(Dim_Department), REMOVEFILTERS(Dim_Location),
        REMOVEFILTERS(Dim_Employee), REMOVEFILTERS(Dim_TenureBand))'''
    at_end = lambda expr: f"{last_month}\nRETURN\n    CALCULATE({expr}, Fact_Headcount[month_end] = LastMonth)"
    w, a, t, r, p, o = "Workforce", "Attrition", "Time comparison", "Recruitment", "Performance", "Real OPM"
    return [
        ("Headcount", at_end("COUNTROWS(Fact_Headcount)"), "int", w, "Employees at the last month-end of the period."),
        ("Average Headcount", '''
            DIVIDE(
                COUNTROWS(Fact_Headcount),
                CALCULATE(DISTINCTCOUNT(Fact_Headcount[month_end]),
                    REMOVEFILTERS(Dim_Department), REMOVEFILTERS(Dim_Location),
                    REMOVEFILTERS(Dim_Employee), REMOVEFILTERS(Dim_TenureBand)))''', "dec", w,
         "Mean of month-end headcounts in the period."),
        ("New Hires", "COUNTROWS(Fact_Hire)", "int", w, "Employees hired in the period."),
        ("Average Salary", at_end("AVERAGE(Fact_Headcount[annual_salary])"), "money", w, "Mean salary at period end (USD)."),
        ("Total Salary Cost", f'''{last_month}
RETURN
    SUMX(FILTER(Fact_Headcount, Fact_Headcount[month_end] = LastMonth), Fact_Headcount[annual_salary])''',
         "money", w, "Annual salary bill at period end (USD)."),
        ("Female %", 'DIVIDE(CALCULATE([Headcount], Dim_Employee[gender] = "Female"), [Headcount])', "pct", w,
         "Share of employees recorded as female."),
        ("Average Age", f'''{last_month}
RETURN
    AVERAGEX(FILTER(Fact_Headcount, Fact_Headcount[month_end] = LastMonth), RELATED(Dim_Employee[age]))''',
         "dec", w, "Mean age of employees at period end."),
        ("Average Tenure Years", f'''{last_month}
RETURN
    AVERAGEX(FILTER(Fact_Headcount, Fact_Headcount[month_end] = LastMonth), Fact_Headcount[tenure_years])''',
         "dec", w, "Mean length of service at period end."),
        ("Average Increment %", "DIVIDE(CALCULATE(AVERAGE(Fact_Salary[increment_pct]), Fact_Salary[increment_pct] > 0), 100)",
         "pct", w, "Mean April pay rise."),
        ("Exits", "COUNTROWS(Fact_Exit)", "int", a, "Employees who left in the period."),
        ("Month-ends Employed", "COUNTROWS(Fact_Headcount)", "int", w,
         "Month-end snapshots in which the person was employed; lists everyone present in a period, leavers included."),
        ("Voluntary Exits", 'CALCULATE([Exits], Fact_Exit[exit_type] = "Voluntary")', "int", a, "Resignations and retirements."),
        ("Attrition Rate", "DIVIDE([Exits], [Average Headcount])", "pct", a,
         "Exits divided by average headcount for the selected period (not annualised)."),
        ("Voluntary Attrition Rate", "DIVIDE([Voluntary Exits], [Average Headcount])", "pct", a, "Voluntary exits / average headcount."),
        ("Attrition Rate 12M", '''
            VAR PeriodEnd = MAX(Dim_Date[Date])
            RETURN
                CALCULATE([Attrition Rate], DATESINPERIOD(Dim_Date[Date], PeriodEnd, -12, MONTH))''', "pct", a,
         "Attrition over the 12 months ending on the last selected date."),
        ("Company Attrition Rate", "CALCULATE([Attrition Rate], REMOVEFILTERS(Dim_Department))", "pct", a,
         "Attrition ignoring the department filter."),
        ("Attrition vs Company", "[Attrition Rate] - [Company Attrition Rate]", "pct", a, "Gap to the company rate."),
        ("Attrition Rank", '''
            IF(HASONEVALUE(Dim_Department[department]),
                RANKX(ALL(Dim_Department[department]), [Attrition Rate], , DESC))''', "int", a,
         "1 = department with the highest attrition."),
        ("Share of Exits by Reason", "DIVIDE([Exits], CALCULATE([Exits], ALL(Fact_Exit[exit_reason])))", "pct", a,
         "Each reason's share of exits."),
        ("Early Leavers", "COUNTROWS(CALCULATETABLE(Fact_Exit, Fact_Exit[tenure_years] < 1))", "int", a,
         "Left within one year of joining."),
        ("Headcount PY", "CALCULATE([Headcount], SAMEPERIODLASTYEAR(Dim_Date[Date]))", "int", t, "Headcount a year earlier."),
        ("Headcount YoY %", "DIVIDE([Headcount] - [Headcount PY], [Headcount PY])", "pct", t, "Headcount growth year on year."),
        ("New Hires PY", "CALCULATE([New Hires], SAMEPERIODLASTYEAR(Dim_Date[Date]))", "int", t, "Hires in the same period last year."),
        ("Exits PY", "CALCULATE([Exits], SAMEPERIODLASTYEAR(Dim_Date[Date]))", "int", t, "Exits in the same period last year."),
        ("Exits PM", "CALCULATE([Exits], DATEADD(Dim_Date[Date], -1, MONTH))", "int", t, "Exits in the previous month."),
        ("Exits MoM Change", "IF(NOT ISBLANK([Exits PM]), [Exits] - [Exits PM])", "int", t, "Change from the previous month."),
        ("Exits YTD", "CALCULATE([Exits], DATESYTD(Dim_Date[Date]))", "int", t, "Running total within the year."),
        ("Exits Running Total", '''
            VAR PeriodEnd = MAX(Dim_Date[Date])
            RETURN
                CALCULATE([Exits], FILTER(ALL(Dim_Date), Dim_Date[Date] <= PeriodEnd))''', "int", t,
         "Running total since the first month."),
        ("Selected KPI", '''
            SWITCH(SELECTEDVALUE(KPI_Selector[KPI], "Headcount"),
                "Headcount", [Headcount],
                "New Hires", [New Hires],
                "Exits", [Exits],
                "Attrition Rate", [Attrition Rate],
                "Average Salary", [Average Salary])''',
         '=SWITCH(SELECTEDVALUE(KPI_Selector[KPI]), "Attrition Rate", "0.0%", "#,0")', w, "KPI chosen in the slicer."),
        ("Selected KPI Title", 'SELECTEDVALUE(KPI_Selector[KPI], "Headcount") & " by department"', "text", w, "Chart caption."),
        ("Applications", "COUNTROWS(Fact_Application)", "int", r, "Applications received in the period."),
        ("Interviews", "CALCULATE([Applications], NOT ISBLANK(Fact_Application[interview_date]))", "int", r, "Applications that reached interview."),
        ("Offers", "CALCULATE([Applications], NOT ISBLANK(Fact_Application[offer_date]))", "int", r, "Applications that got an offer."),
        ("Hired Applicants", "CALCULATE([Applications], NOT ISBLANK(Fact_Application[hire_date]))", "int", r,
         "Applications from the period that ended in a hire."),
        ("Interview to Hire %", "DIVIDE([Hired Applicants], [Interviews])", "pct", r, "Hires per interview."),
        ("Avg Days to Hire", '''
            AVERAGEX(
                FILTER(Fact_Application, NOT ISBLANK(Fact_Application[hire_date])),
                Fact_Application[days_to_hire])''', "dec", r, "Application to start date."),
        ("Hires by Start Date", "CALCULATE([Hired Applicants], USERELATIONSHIP(Fact_Application[hire_date], Dim_Date[Date]))",
         "int", r, "Hired applicants placed by start date."),
        ("Average Rating", "AVERAGE(Fact_Performance[rating])", "dec", p, "Mean review rating (1-5)."),
        ("Avg Target Achievement %", "DIVIDE(AVERAGE(Fact_Performance[target_achievement_pct]), 100)", "pct", p, "Mean share of target met."),
        ("Avg Training Hours", "AVERAGE(Fact_Performance[training_hours])", "dec", p, "Training hours per review."),
        ("High Performer %", '''
            DIVIDE(
                CALCULATE(COUNTROWS(Fact_Performance), Fact_Performance[rating] >= 4),
                CALCULATE(COUNTROWS(Fact_Performance), NOT ISBLANK(Fact_Performance[rating])))''', "pct", p,
         "Share of rated reviews at 4 or 5."),
        ("Reviews", "COUNTROWS(Fact_Performance)", "int", p, "Number of reviews."),
        ("Employees Reviewed", "DISTINCTCOUNT(Fact_Performance[employee_id])", "int", p, "People with at least one review."),
        ("Absence Rate", '''
            DIVIDE(
                SUM(Fact_Attendance[absence_days]),
                CALCULATE(SUM(Fact_Attendance[working_days]), NOT ISBLANK(Fact_Attendance[absence_days])))''', "pct", p,
         "Absence days / working days, ignoring records with no usable absence figure."),
        ("Leave Days", "SUM(Fact_Attendance[leave_days])", "int", p, "Leave days taken."),
        ("Real Headcount", '''
            VAR LastMonth = MAX(Real_Month[month])
            RETURN
                CALCULATE(COUNTROWS(Real_Headcount), Real_Month[month] = LastMonth)''', "int", o,
         "REAL. Employees in the latest selected snapshot."),
        ("Real Average Headcount", '''
            AVERAGEX(
                FILTER(VALUES(Real_Month[month]), Real_Month[month] >= 202501),
                CALCULATE(COUNTROWS(Real_Headcount)))''', "dec", o, "REAL. Mean monthly headcount from Jan 2025."),
        ("Real Hires", "COUNTROWS(Real_Hire)", "int", o, "REAL. Hires and transfers in."),
        ("Real Separations", "COUNTROWS(Real_Separation)", "int", o, "REAL. All separations."),
        ("Real Deferred Resignations", 'CALCULATE([Real Separations], Real_Separation[exit_group] = "Deferred resignation")',
         "int", o, "REAL. Separations flagged as deferred resignation."),
        ("Real Other Separations", 'CALCULATE([Real Separations], Real_Separation[exit_group] = "Other separation")',
         "int", o, "REAL. All other separations."),
        ("Real Separation Rate", "DIVIDE([Real Separations], [Real Average Headcount])", "pct", o,
         "REAL. Separations / average headcount for the selected months."),
        ("Real Rate Excl Deferred", "DIVIDE([Real Other Separations], [Real Average Headcount])", "pct", o,
         "REAL. Rate without deferred resignations."),
        ("Real Average Pay", '''
            VAR LastMonth = MAX(Real_Month[month])
            RETURN
                CALCULATE(AVERAGE(Real_Headcount[pay]), Real_Month[month] = LastMonth)''', "money", o,
         "REAL. Mean published basic pay; redacted values are excluded."),
        ("Real Pay Not Published %", '''
            VAR LastMonth = MAX(Real_Month[month])
            VAR Staff = CALCULATETABLE(Real_Headcount, Real_Month[month] = LastMonth)
            RETURN
                DIVIDE(COUNTROWS(FILTER(Staff, ISBLANK(Real_Headcount[pay]))), COUNTROWS(Staff))''', "pct", o,
         "REAL. Share of employees whose pay is redacted."),
        ("Real Average Service Years", '''
            VAR LastMonth = MAX(Real_Month[month])
            RETURN
                CALCULATE(AVERAGE(Real_Headcount[service_years]), Real_Month[month] = LastMonth)''', "dec", o,
         "REAL. Mean years of federal service."),
    ]


def relationships() -> list[tuple]:
    links = []
    for fact, date_column, keys in (
            ("Fact_Headcount", "month_end", ["department_id", "location_id", "employee_id", "tenure_band"]),
            ("Fact_Exit", "exit_date", ["department_id", "location_id", "employee_id", "tenure_band"]),
            ("Fact_Hire", "hire_date", ["department_id", "location_id", "employee_id"]),
            ("Fact_Application", "application_date", ["department_id"]),
            ("Fact_Attendance", "month_end", ["department_id", "location_id", "employee_id"]),
            ("Fact_Performance", "review_date", ["department_id", "location_id", "employee_id"]),
            ("Fact_Salary", "effective_date", ["department_id", "employee_id"])):
        links.append((f"{fact}.{date_column}", "Dim_Date.Date", True))
        dims = {"department_id": "Dim_Department", "location_id": "Dim_Location",
                "employee_id": "Dim_Employee", "tenure_band": "Dim_TenureBand"}
        links += [(f"{fact}.{k}", f"{dims[k]}.{k}", True) for k in keys]
    links.append(("Fact_Application.hire_date", "Dim_Date.Date", False))
    links += [(f"{t}.month", "Real_Month.month", True) for t in ("Real_Headcount", "Real_Hire", "Real_Separation")]
    return links


# ---------------------------------------------------------------------------- pages
def header(title: str) -> list:
    """Page title plus the synced Year and Department slicers."""
    return [text((16, 8, 700, 48), f"SYNTHETIC DATA  |  {title}", 18),
            slicer((900, 6, 170, 62), "Dim_Date.Year", "Year", sync="year", selected="2026L"),
            slicer((1086, 6, 178, 62), "Dim_Department.department", "Department", sync="department")]


def card_row(names: list[tuple[str, str]], y: int = 76) -> list:
    width = (1248 - 12 * (len(names) - 1)) // len(names)
    return [card((16 + i * (width + 12), y, width, 96), m, title) for i, (m, title) in enumerate(names)]


def pages() -> list[Page]:
    left, mid, right = 16, 437, 858
    w3 = 406
    overview = Page("overview", "1 Executive Overview", header("Executive Overview") + card_row([
        ("Headcount", "Headcount (period end)"), ("New Hires", "New hires"), ("Exits", "Exits"),
        ("Attrition Rate 12M", "Attrition rate (12 months)"), ("Average Salary", "Average salary (USD)"),
        ("Female %", "Female share")]) + [
        visual("lineChart", (left, 184, 827, 204), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Headcount]"]},
               "Headcount at each month-end", sort=("Dim_Date.YearMonth", "Ascending")),
        visual("donutChart", (right, 184, w3, 204), {"Category": ["Dim_Employee.gender"], "Y": ["[Headcount]"]},
               "Gender distribution"),
        slicer((left, 396, 220, 66), "KPI_Selector.KPI", "Choose a KPI", selected="'Headcount'", single=True),
        visual("clusteredBarChart", (left, 468, 611, 244), {"Category": ["Dim_Department.department"],
               "Y": ["[Selected KPI]"]}, "Selected KPI by department", sort=("[Selected KPI]", "Descending")),
        visual("tableEx", (640, 396, 624, 316), {"Values": ["Dim_Date.Month", "[Headcount]", "[Headcount PY]",
               "[Headcount YoY %]", "[New Hires]", "[New Hires PY]"]}, "Compared with the same month last year")])

    attrition = Page("attrition", "2 Attrition Analysis", header("Attrition Analysis") + card_row([
        ("Exits", "Exits"), ("Attrition Rate", "Attrition rate (selected period)"),
        ("Voluntary Attrition Rate", "Voluntary attrition rate"), ("Early Leavers", "Left within 1 year"),
        ("Exits PY", "Exits, same period last year")]) + [
        visual("clusteredBarChart", (left, 184, w3, 256), {"Category": ["Dim_Department.department"],
               "Y": ["[Attrition Rate]"]}, "Attrition rate by department (right-click to drill through)",
               sort=("[Attrition Rate]", "Descending")),
        visual("clusteredBarChart", (mid, 184, w3, 256), {"Category": ["Fact_Exit.exit_reason"], "Y": ["[Exits]"]},
               "Why people leave", sort=("[Exits]", "Descending")),
        visual("clusteredColumnChart", (right, 184, w3, 256), {"Category": ["Dim_Employee.age_band"],
               "Y": ["[Attrition Rate]"]}, "Attrition rate by age group (unknown age excluded)",
               sort=("Dim_Employee.age_band", "Ascending"), exclude=("Dim_Employee.age_band", "'Unknown'")),
        visual("lineChart", (left, 452, w3, 256), {"Category": ["Dim_Date.YearMonth"],
               "Y": ["[Exits]"]}, "Monthly exits", sort=("Dim_Date.YearMonth", "Ascending")),
        visual("clusteredColumnChart", (mid, 452, w3, 256), {"Category": ["Dim_TenureBand.tenure_band"],
               "Y": ["[Attrition Rate]"]}, "Attrition rate by length of service",
               sort=("Dim_TenureBand.tenure_band", "Ascending")),
        visual("tableEx", (right, 452, w3, 256), {"Values": ["Dim_Department.department", "[Exits]",
               "[Attrition Rate]", "[Attrition vs Company]", "[Attrition Rank]"]}, "Department ranking",
               sort=("[Attrition Rate]", "Descending"))])

    recruitment = Page("recruitment", "3 Recruitment Analytics", header("Recruitment Analytics") + card_row([
        ("Applications", "Applications"), ("Interviews", "Interviews"), ("Hired Applicants", "Hired applicants"),
        ("Interview to Hire %", "Interview-to-hire"), ("Avg Days to Hire", "Average days to hire")]) + [
        visual("funnel", (left, 184, w3, 256), {"Y": ["[Applications]", "[Interviews]", "[Offers]", "[Hired Applicants]"]},
               "Recruitment funnel",
               objects={"labels": [{"properties": {"labelDisplayUnits": {"expr": {"Literal": {"Value": "1D"}}}}}]}),
        visual("clusteredBarChart", (mid, 184, w3, 256), {"Category": ["Fact_Application.source"],
               "Y": ["[Interview to Hire %]"]}, "Interview-to-hire by source", sort=("[Interview to Hire %]", "Descending")),
        visual("clusteredBarChart", (right, 184, w3, 256), {"Category": ["Fact_Application.source"],
               "Y": ["[Avg Days to Hire]"]}, "Days to hire by source", sort=("[Avg Days to Hire]", "Ascending")),
        visual("lineChart", (left, 452, 617, 256), {"Category": ["Dim_Date.YearMonth"],
               "Y": ["[Applications]", "[Hires by Start Date]"]}, "Applications and hires by month (late 2026 incomplete)",
               sort=("Dim_Date.YearMonth", "Ascending")),
        visual("tableEx", (647, 452, 617, 256), {"Values": ["Fact_Application.source", "[Applications]",
               "[Interviews]", "[Hired Applicants]", "[Interview to Hire %]", "[Avg Days to Hire]"]},
               "Source effectiveness", sort=("[Hired Applicants]", "Descending"))])

    performance = Page("performance", "4 Performance Analytics", header("Performance Analytics") + card_row([
        ("Average Rating", "Average rating (1-5)"), ("High Performer %", "Rated 4 or 5"),
        ("Avg Target Achievement %", "Target achievement"), ("Avg Training Hours", "Training hours"),
        ("Absence Rate", "Absence rate")]) + [
        visual("clusteredBarChart", (left, 184, w3, 256), {"Category": ["Dim_Department.department"],
               "Y": ["[Average Rating]"]}, "Average rating by department", sort=("[Average Rating]", "Descending")),
        visual("clusteredColumnChart", (mid, 184, w3, 256), {"Category": ["Fact_Performance.rating"],
               "Y": ["[Reviews]"]}, "Rating distribution", sort=("Fact_Performance.rating", "Ascending")),
        visual("clusteredColumnChart", (right, 184, w3, 256), {"Category": ["Fact_Performance.rating"],
               "Y": ["[Avg Training Hours]"]}, "Training hours by rating", sort=("Fact_Performance.rating", "Ascending")),
        visual("lineChart", (left, 452, 617, 256), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Absence Rate]"]},
               "Absence rate by month", sort=("Dim_Date.YearMonth", "Ascending")),
        visual("tableEx", (647, 452, 617, 256), {"Values": ["Dim_Department.department", "[Reviews]",
               "[Average Rating]", "[Avg Target Achievement %]", "[Avg Training Hours]", "[Absence Rate]"]},
               "Department performance")])

    demographics = Page("demographics", "5 Workforce Demographics", header("Workforce Demographics") + card_row([
        ("Headcount", "Headcount"), ("Female %", "Female share"), ("Average Age", "Average age"),
        ("Average Tenure Years", "Average years of service"), ("Total Salary Cost", "Annual salary bill (USD)")]) + [
        visual("clusteredColumnChart", (left, 184, 617, 256), {"Category": ["Dim_Employee.age_band"],
               "Series": ["Dim_Employee.gender"], "Y": ["[Headcount]"]}, "Age and gender",
               sort=("Dim_Employee.age_band", "Ascending")),
        visual("clusteredBarChart", (647, 184, 617, 256), {"Category": ["Dim_Department.department"],
               "Y": ["[Headcount]"]}, "Headcount by department", sort=("[Headcount]", "Descending")),
        visual("donutChart", (left, 452, w3, 256), {"Category": ["Dim_Location.region"], "Y": ["[Headcount]"]},
               "Headcount by region"),
        visual("tableEx", (mid, 452, 827, 256), {"Values": ["Dim_Location.country", "Dim_Location.location",
               "[Headcount]", "[Female %]", "[Average Salary]"]}, "Geography", sort=("[Headcount]", "Descending"))])

    note = ("Not a normal year: the federal deferred resignation program (pay and benefits to 30 Sep 2025; OPM email, "
            "28 Jan 2025) and SBA's announced 43% workforce reduction (SBA release 25-38, 21 Mar 2025) fall in this "
            "period. Sources are listed in the README.")
    real = Page("real", "6 REAL Case Study (OPM)", [
        text((16, 8, 900, 44), "REAL DATA (OPM)  |  U.S. Small Business Administration", 18, color="#8A3B12"),
        slicer((1086, 6, 178, 62), "Real_Month.year", "Year"),
        text((16, 44, 1060, 52), note, 9, False, "#8A3B12")] + card_row([
        ("Real Headcount", "Headcount (latest month)"), ("Real Hires", "Hires and transfers in"),
        ("Real Deferred Resignations", "Deferred resignations"), ("Real Other Separations", "Other separations"),
        ("Real Rate Excl Deferred", "Excl. deferred, period rate"), ("Real Pay Not Published %", "Pay not published")], 98) + [
        visual("clusteredColumnChart", (left, 204, 617, 248), {"Category": ["Real_Month.month_label"],
               "Y": ["[Real Deferred Resignations]", "[Real Other Separations]", "[Real Hires]"]},
               "Monthly exits (deferred shown separately) and hires", sort=("Real_Month.month_label", "Ascending"),
               objects={"valueAxis": [{"properties": {"labelDisplayUnits": {"expr": {"Literal": {"Value": "1D"}}}}}]}),
        visual("lineChart", (647, 204, 617, 248), {"Category": ["Real_Month.month_label"], "Y": ["[Real Headcount]"]},
               "Headcount by month (Dec 2024 = opening)", sort=("Real_Month.month_label", "Ascending")),
        visual("barChart", (left, 460, 617, 248), {"Category": ["Real_Separation.separation_category"],
               "Series": ["Real_Separation.exit_group"], "Y": ["[Real Separations]"]}, "Separation types (stacked)",
               objects={"categoryAxis": [{"properties": {
                   "preferredCategoryWidth": {"expr": {"Literal": {"Value": "20D"}}},
                   "maxMarginFactor": {"expr": {"Literal": {"Value": "45L"}}},
                   "innerPadding": {"expr": {"Literal": {"Value": "10L"}}}}}]},
               sort=("[Real Separations]", "Descending")),
        visual("clusteredColumnChart", (647, 460, 300, 248), {"Category": ["Real_Headcount.age_bracket"],
               "Y": ["[Real Headcount]"]}, "Age (latest month)", sort=("Real_Headcount.age_bracket", "Ascending")),
        visual("tableEx", (959, 460, 305, 248), {"Values": ["Real_Headcount.service_band", "[Real Headcount]",
               "[Real Average Pay]"]}, "Federal service and published pay",
               sort=("Real_Headcount.service_band", "Ascending"))])

    back = lambda: visual("actionButton", (16, 8, 40, 40), link_back=True,
                          objects={"icon": [{"properties": {"shapeType": {"expr": {"Literal": {"Value": "'back'"}}}},
                                     "selector": {"id": "default"}}]})
    employee = Page("employee_detail", "Employee Detail", [
        back(), text((64, 8, 700, 44), "SYNTHETIC DATA  |  Employee detail (drill-through)", 18),
        visual("tableEx", (16, 70, 1248, 150), {"Values": ["Dim_Employee.employee_id", "Dim_Employee.department",
               "Dim_Employee.location", "Dim_Employee.gender", "Dim_Employee.age", "Dim_Employee.hire_date",
               "Dim_Employee.status", "Dim_Employee.exit_date", "Dim_Employee.exit_reason"]}, "Profile"),
        visual("tableEx", (16, 232, 617, 476), {"Values": ["Fact_Salary.effective_date", "Fact_Salary.salary_band",
               "Fact_Salary.annual_salary", "Fact_Salary.increment_pct"]}, "Salary history"),
        visual("tableEx", (647, 232, 617, 476), {"Values": ["Fact_Performance.review_date", "Fact_Performance.rating",
               "Fact_Performance.target_achievement_pct", "Fact_Performance.training_hours"]}, "Reviews")],
        drill_field="Dim_Employee.employee_id", keep_filters=False)

    department = Page("department_detail", "Department Detail", [
        back(), text((64, 8, 700, 44), "SYNTHETIC DATA  |  Department detail (drill-through)", 18)] + card_row([
        ("Headcount", "Headcount"), ("Exits", "Exits"), ("Attrition Rate", "Attrition rate"),
        ("Company Attrition Rate", "Company rate"), ("Average Rating", "Average rating")], 64) + [
        visual("lineChart", (16, 172, 1248, 220), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Exits Running Total]"]},
               "Exits, running total since Jan 2023", sort=("Dim_Date.YearMonth", "Ascending")),
        visual("tableEx", (16, 404, 1248, 304), {"Values": ["Dim_Employee.employee_id", "Dim_Employee.location",
               "Dim_Employee.hire_date", "Dim_Employee.status", "Dim_Employee.exit_reason", "[Exits]",
               "[Month-ends Employed]"]}, "Everyone employed in the period, leavers first (right-click to drill through)",
               sort=("[Exits]", "Descending"))],
        drill_field="Dim_Department.department")

    return [overview, attrition, recruitment, performance, demographics, real, employee, department]


def build(data_folder: str = PLACEHOLDER, root: Path = ROOT / "dashboard") -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{NAME}.SemanticModel").mkdir(exist_ok=True)
    write_model(root / f"{NAME}.SemanticModel", NAME, tables(), relationships(), expressions(data_folder))
    write_report(root / f"{NAME}.Report", NAME, pages(), theme("WorkforceTheme"))
    write_project(root, NAME)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", default=PLACEHOLDER)
    build(parser.parse_args().data_folder)
    print("Power BI project written to dashboard/")
