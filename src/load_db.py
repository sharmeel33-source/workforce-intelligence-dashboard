"""Build data/processed/workforce.db from the raw files.

Python only loads text into staging tables; all cleaning is in sql/cleaning.sql.

Run:  python src/load_db.py
"""
from __future__ import annotations

import logging
import sqlite3
import sys
from pathlib import Path

import pandas as pd

log = logging.getLogger("load_db")

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "data" / "raw" / "synthetic"
REAL = ROOT / "data" / "processed" / "real"
DB = ROOT / "data" / "processed" / "workforce.db"


def read_text(path: Path) -> pd.DataFrame:
    """Read a CSV or Excel file with every value kept as text."""
    if path.suffix == ".xlsx":
        return pd.read_excel(path, dtype=str).fillna("")
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def staging_tables(synthetic: Path, real: Path) -> dict[str, pd.DataFrame]:
    """All raw tables keyed by staging table name."""
    tables = {f"stg_{n}": read_text(synthetic / f"{n}.csv")
              for n in ("departments", "locations", "employees", "attrition", "recruitment")}
    years = sorted(synthetic.glob("attendance_*.csv"))
    if not years:
        raise FileNotFoundError(f"No attendance files in {synthetic}; run src/generate_data.py")
    tables["stg_attendance"] = pd.concat([read_text(p) for p in years], ignore_index=True)  # append
    for name in ("performance", "salary"):
        tables[f"stg_{name}"] = read_text(synthetic / f"{name}.xlsx")
    for name in ("employment", "accessions", "separations"):
        tables[f"stg_opm_{name}"] = read_text(real / f"opm_sba_{name}.csv.gz")
    return tables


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


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        connection = build()
    except (OSError, sqlite3.Error, pd.errors.ParserError) as error:
        log.error("Database build failed: %s", error)
        return 1
    for table in ("dim_employee", "fact_exit", "fact_headcount", "fact_application", "fact_attendance",
                  "fact_performance", "fact_salary", "real_headcount", "real_hire", "real_separation"):
        log.info("%-18s %7s rows", table, connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    connection.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
