"""Write documentation/KPI_VERIFICATION.md and the DAX test query file.

DAX results are read from tests/dax/dax_results.json, which only exists if
tests/dax/run_dax_tests.ps1 was actually run against Power BI Desktop.

Run:  python src/verify.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from load_db import ROOT, build

sys.path.insert(0, str(ROOT / "tests"))
from kpi_cases import CASES  # noqa: E402

DAX_DIR = ROOT / "tests" / "dax"


def same(a: float, b: float) -> bool:
    return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


def fmt(value) -> str:
    if value is None:
        return "-"
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.6f}".rstrip("0")


def write_dax() -> None:
    """One EVALUATE ROW with a column per KPI, plus the expected values."""
    DAX_DIR.mkdir(parents=True, exist_ok=True)
    rows = ",\n".join(f'    "{name}", {case[4]}' for name, case in ((c[0], c) for c in CASES))
    (DAX_DIR / "dax_tests.dax").write_text(f"EVALUATE\nROW(\n{rows}\n)\n", encoding="utf-8", newline="\n")


def main() -> int:
    write_dax()
    connection = build()
    results_file = DAX_DIR / "dax_results.json"
    dax = json.loads(results_file.read_text(encoding="utf-8-sig")) if results_file.exists() else {}
    expected = {}
    lines = ["# KPI verification", "",
             "Expected values: plain Python loops over the simulation truth (SYNTHETIC) or over the OPM "
             "extract rows (REAL). SQL: `data/processed/workforce.db`. DAX: `tests/dax/run_dax_tests.ps1` "
             "run against the model refreshed in Power BI Desktop.", "",
             "| KPI | Definition | Expected | SQL | DAX | Result |", "|---|---|---|---|---|---|"]
    failures = 0
    for name, definition, python_value, sql, _ in CASES:
        want = float(python_value())
        got = connection.execute(sql).fetchone()[0]
        expected[name] = want
        checks = [same(want, got)]
        dax_text = "to be checked by me"
        if name in dax:
            checks.append(same(want, dax[name]))
            dax_text = fmt(dax[name])
        status = ("PASS" if name in dax else "PASS (SQL only)") if all(checks) else "FAIL"
        failures += status == "FAIL"
        lines.append(f"| {name} | {definition} | {fmt(want)} | {fmt(got)} | {dax_text} | {status} |")
    lines += ["", f"{len(CASES)} KPIs, {failures} failures, {sum(c[0] in dax for c in CASES)} with a DAX result."]
    (ROOT / "documentation").mkdir(exist_ok=True)
    (ROOT / "documentation" / "KPI_VERIFICATION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (DAX_DIR / "expected.json").write_text(json.dumps(expected, indent=1), encoding="utf-8", newline="\n")
    print("\n".join(lines[-1:]))
    for line in lines:
        if "FAIL |" in line:
            print(line)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
