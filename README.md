# Workforce Intelligence Dashboard

## Project overview
A Power BI dashboard for workforce analysis (attrition, recruitment, performance and demographics), with the same figures reproduced in SQL and Python, and a separate case study on public U.S. federal workforce data.

> **Data notice.** Pages 1-5 use **SYNTHETIC** data about a fictional company. Nothing on them is a finding about real people or a real organisation.
> Page 6 uses **REAL** public data from OPM (U.S. Small Business Administration). The two are never combined in a KPI.

## Business problem
An HR Director needs to know why people leave, which departments lose the most, and how the workforce is changing.

## Project objectives
- Show where and when people leave, by department and length of service
- Compare recruitment sources by conversion and time to hire
- Let a reader move from a company figure to a department and then to one employee record
- Keep every key figure reproducible outside Power BI

## Main features
- Six report pages plus employee and department drill-through pages
- Year and department slicers, a KPI switch, previous-year and previous-month comparisons
- The same cleaning rules in Power Query and SQL, both checked against independent values
- 30 KPIs verified three ways: see [KPI_VERIFICATION](documentation/KPI_VERIFICATION.md)

## Technology stack
Power BI (PBIP, TMDL, PBIR), DAX, Power Query (M), SQL (SQLite), Excel, Python (data generation, download, loading, tests).

## Technical architecture
```mermaid
flowchart LR
  subgraph SYNTHETIC
    G[generate_data.py] --> R[(raw CSV and Excel<br>with deliberate errors)]
  end
  subgraph REAL
    O[data.opm.gov] --> D[download_opm.py] --> X[(agency extract)]
  end
  R --> PQ[Power Query cleaning] --> M[Star schema + DAX] --> P[Power BI pages]
  X --> PQ
  R --> SQL[SQLite + cleaning.sql] --> A[analysis queries]
  X --> SQL
  T[plain Python expected values] -.checks.-> SQL
  T -.checks.-> M
```

## Data sources
| Data | Type | Source and terms |
|---|---|---|
| Company HR records | SYNTHETIC | `src/generate_data.py`, fixed seed 42 |
| Federal employment, accessions, separations | REAL | U.S. Office of Personnel Management, [data.opm.gov](https://data.opm.gov), public API. No licence or terms page was found on the pages read; OPM is credited as the source. |

Context cited for page 6:
- OPM, [Original email to employees](https://www.opm.gov/fork/original-email-to-employees/), 28 January 2025 (deferred resignation: pay and benefits to 30 September 2025).
- SBA, [news release 25-38](https://legacy.sba.gov/article/2025/03/21/small-business-administration-announces-agency-wide-reorganization), 21 March 2025 (announced a 43% workforce reduction through voluntary resignations, expiry of COVID-era and other term appointments, and limited reductions in force).

Transformations: see [DATA_DICTIONARY](documentation/DATA_DICTIONARY.md).

## Methodology
1. A seeded generator creates the synthetic HR records, including deliberate data errors. A script downloads the OPM extract.
2. Power Query cleans the files for Power BI; `sql/cleaning.sql` applies the same rules in SQLite.
3. A star schema and DAX measures feed the report. Attrition is exits divided by average month-end headcount over the period.
4. Expected values are computed in plain Python and compared with the SQL and DAX results.

## Screenshots
![Executive overview](screenshots/1_executive_overview.png)
![Real case study](screenshots/6_real_opm_case_study.png)
![Attrition](screenshots/2_attrition.png)
![Recruitment](screenshots/3_recruitment.png)
![Performance](screenshots/4_performance.png)
![Demographics](screenshots/5_demographics.png)

## Installation (Windows)
Needs Python 3.10+, Git, and Power BI Desktop for the dashboard.

```powershell
git clone https://github.com/sharmeel33-source/workforce-intelligence-dashboard.git
cd workforce-intelligence-dashboard
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## How to run
**Quickest look:** download [`dashboard/WorkforceIntelligence.pbix`](dashboard/WorkforceIntelligence.pbix) and open it in Power BI Desktop. It already holds the data, so nothing needs to be set up or refreshed.

```powershell
.venv\Scripts\python src\load_db.py       # builds data\processed\workforce.db
.venv\Scripts\python src\run_queries.py   # writes reports\
```

Dashboard:
1. Open `dashboard\WorkforceIntelligence.pbip` in Power BI Desktop.
2. **Home > Transform data (arrow) > Edit parameters** and set `DataFolder` to the full path of this repo's `data` folder.
3. Select **Apply changes**, then **Refresh**.

To re-download the real data (about 2 GB of raw files, kept out of Git): `.venv\Scripts\python src\download_opm.py`.

## Testing and validation
```powershell
.venv\Scripts\python src\verify.py        # KPI verification
.venv\Scripts\python -m pytest -q
```

- Automated tests cover cleaning, edge cases such as empty or missing files, repeatable data generation, and the SQL and DAX results.
- [30 KPIs](documentation/KPI_VERIFICATION.md) are compared across Python, SQL and DAX. The DAX values are run with `tests\dax\run_dax_tests.ps1` while the report is open in Power BI Desktop.

## Results and outputs
### Key findings: SYNTHETIC (12 months to November 2026)
These show what the dashboard can reveal. The patterns were built into the simulation.
- Attrition was **17.2%** (339 exits, average headcount 1,972.7).
- **Customer Support 26.96%** and **Sales 22.46%** were highest; Engineering lowest at 10.35%.
- Staff in their first year left at **32.23%**, about twice the 16.46% for years 1-3.
- **Referral** converted 36.87% of interviews to hires in 24.2 days; Job Board 10.09% in 33.3 days.

### Key findings: REAL (SBA, January 2025 to October 2026)
**This is not a normal period**, so none of these rates should be read as typical.
- Headcount went from **8,611** (December 2024) to **4,890** (October 2026).
- 4,308 separations, of which **1,610 were deferred resignations** (1,180 effective September 2025).
- 2025: 45.66% of average headcount left; **24.12% excluding deferred resignations**.
- January to October 2026: 17.74% (17.60% excluding deferred resignations).
- The largest category was *Termination (expired appointment/other)*: 1,951 records. The SBA release names expiry of term appointments as one of its methods.

### Outputs
- Power BI project in `dashboard/`
- [SQL query results](reports/query_results.md)
- [KPI verification table](documentation/KPI_VERIFICATION.md)

## Documentation
[Technical guide](documentation/TECHNICAL_GUIDE.md) · [Data dictionary](documentation/DATA_DICTIONARY.md) · [Decisions](documentation/DECISIONS.md) · [KPI verification](documentation/KPI_VERIFICATION.md)

## Limitations
- Synthetic findings are not evidence about any real workforce.
- OPM data has no person ID, gender, performance, recruitment or attendance fields, and no exit reason beyond the separation category.
- Some pay and location values are redacted.
- The OPM headcount for SBA differs from the "nearly 6,500" in the SBA release; neither source read explains the difference.
- Change in headcount does not exactly equal hires minus separations, because actions are reported late.
- The simulation is simpler than a real company: hiring follows a fixed plan, so month-end headcount rises almost in a straight line; every offer is accepted, so offers equal hires; and unsuccessful applications exist only around successful hires, so the last weeks of 2026 show very few applications.
- Page 6 rates are for the selected period and are not annualised. With no year selected they cover 22 months.
- The smallest separation types on page 6 need a scroll.
- Slicers, the KPI switch, both drill-throughs and the back buttons were exercised in Power BI Desktop 2.161 by an automated script. The owner has also checked the loaded report by hand. The report has not been published to the Power BI service.

## Project ownership
Owner and maintainer: Mohammed Sharmeel
