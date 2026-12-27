# KPI verification

Expected values: plain Python loops over the simulation truth (SYNTHETIC) or over the OPM extract rows (REAL). SQL: `data/processed/workforce.db`. DAX: `tests/dax/run_dax_tests.ps1` run against the model refreshed in Power BI Desktop.

| KPI | Definition | Expected | SQL | DAX | Result |
|---|---|---|---|---|---|
| Headcount 30 Nov 2026 | Employed at month end | 2,012 | 2,012 | 2,012 | PASS |
| Headcount 31 Dec 2025 | Employed at month end | 1,935 | 1,935 | 1,935 | PASS |
| New hires 2025 | Hire date in 2025 | 400 | 400 | 400 | PASS |
| Exits 2025 | Exit date in 2025 | 316 | 316 | 316 | PASS |
| Average headcount 2025 | Mean of 12 month-end headcounts | 1,896.5 | 1,896.5 | 1,896.5 | PASS |
| Attrition rate 2025 | Exits / average headcount | 0.166623 | 0.166623 | 0.166623 | PASS |
| Attrition rate 12 months to Nov 2026 | Rolling 12 months | 0.171849 | 0.171849 | 0.171849 | PASS |
| Voluntary attrition 2025 | Voluntary exits / average headcount | 0.139731 | 0.139731 | 0.139731 | PASS |
| Early leavers 2025 | Left with under one year of service | 89 | 89 | 89 | PASS |
| Sales attrition 2025 | Sales exits / Sales average headcount | 0.248705 | 0.248705 | 0.248705 | PASS |
| Average salary 30 Nov 2026 | Mean salary of employees at month end | 79,674.552684 | 79,674.552684 | 79,674.552684 | PASS |
| Salary bill 30 Nov 2026 | Sum of salaries at month end | 160,305,200 | 160,305,200 | 160,305,200 | PASS |
| Female share 30 Nov 2026 | Female / headcount | 0.455765 | 0.455765 | 0.455765 | PASS |
| Average tenure 30 Nov 2026 | Mean years of service | 3.880959 | 3.880959 | 3.880959 | PASS |
| Headcount previous year (2026 selected) | Headcount at 30 Nov 2025 | 1,928 | 1,928 | 1,928 | PASS |
| Exits year to date, June 2025 | Exits 1 Jan - 30 Jun 2025 | 160 | 160 | 160 | PASS |
| Exits change, March vs February 2025 | Month-over-month | 8 | 8 | 8 | PASS |
| Applications 2025 | Applications dated 2025 | 4,507 | 4,507 | 4,507 | PASS |
| Interview-to-hire 2025 | Hired / interviewed | 0.164378 | 0.164378 | 0.164378 | PASS |
| Days to hire 2025 | Hire date - application date | 32.063882 | 32.063882 | 32.063882 | PASS |
| Average rating 2025 | Mean of rated reviews | 3.224468 | 3.224468 | 3.224468 | PASS |
| High performers 2025 | Rated 4-5 / rated reviews | 0.379028 | 0.379028 | 0.379028 | PASS |
| Absence rate 2025 | Absence days / working days | 0.025637 | 0.025637 | 0.025637 | PASS |
| REAL headcount Oct 2026 | OPM snapshot rows | 4,890 | 4,890 | 4,890 | PASS |
| REAL deferred resignations | drp_indicator = Y, Jan 2025 - Oct 2026 | 1,610 | 1,610 | 1,610 | PASS |
| REAL other separations | All other separations | 2,698 | 2,698 | 2,698 | PASS |
| REAL hires and transfers in | Accession records | 684 | 684 | 684 | PASS |
| REAL separation rate excl. deferred, 2025 | Other separations / average headcount | 0.241151 | 0.241151 | 0.241151 | PASS |
| REAL average published pay, Oct 2026 | Redacted pay excluded | 103,608.067955 | 103,608.067955 | 103,608.067955 | PASS |
| REAL pay not published, Oct 2026 | Redacted / headcount | 0.015951 | 0.015951 | 0.015951 | PASS |

30 KPIs, 0 failures, 30 with a DAX result.
