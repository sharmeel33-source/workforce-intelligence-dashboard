"""Run every query in sql/analysis_queries.sql and save the results to reports/.

Run:  python src/run_queries.py
"""
from __future__ import annotations

import logging
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from load_db import DB, ROOT, build

log = logging.getLogger("run_queries")


def parse_queries(text: str) -> dict[str, str]:
    """Split the SQL file on '-- name:' markers into {name: sql}."""
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def run_all(connection: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    """Execute each named query and return the result tables."""
    queries = parse_queries((ROOT / "sql" / "analysis_queries.sql").read_text(encoding="utf-8"))
    return {name: pd.read_sql_query(sql, connection) for name, sql in queries.items()}


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        connection = sqlite3.connect(DB) if DB.exists() else build()
        results = run_all(connection)
    except (OSError, sqlite3.Error) as error:
        log.error("Queries failed: %s", error)
        return 1
    out = ROOT / "reports" / "query_results"
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# Query results", "", "Produced by `python src/run_queries.py`. "
             "Queries named `real_*` use REAL OPM data; all others are SYNTHETIC.", ""]
    for name, frame in results.items():
        frame.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
        log.info("%-28s %4s rows", name, len(frame))
        label = "REAL" if name.startswith("real_") else "SYNTHETIC"
        lines += [f"## {name} ({label})", "", "```", frame.tail(40).to_string(index=False), "```", ""]
    (ROOT / "reports" / "query_results.md").write_text("\n".join(lines), encoding="utf-8")
    connection.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
