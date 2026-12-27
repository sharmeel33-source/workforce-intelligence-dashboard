"""Every KPI: SQL result must equal the independently computed Python value.

DAX results (if they have been produced) are checked too.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from generate_data import make_raw, simulate  # noqa: E402
from kpi_cases import CASES  # noqa: E402
from load_db import build  # noqa: E402

DAX_FILE = ROOT / "tests" / "dax" / "dax_results.json"
DAX = json.loads(DAX_FILE.read_text(encoding="utf-8-sig")) if DAX_FILE.exists() else {}


@pytest.fixture(scope="session")
def db(tmp_path_factory):
    return build(tmp_path_factory.mktemp("db") / "workforce.db")


@pytest.mark.parametrize("name,definition,expected,sql,dax", CASES, ids=[c[0] for c in CASES])
def test_sql_matches_independent_value(db, name, definition, expected, sql, dax):
    assert db.execute(sql).fetchone()[0] == pytest.approx(expected(), rel=1e-9)


@pytest.mark.skipif(not DAX, reason="DAX tests not run (needs Power BI Desktop)")
@pytest.mark.parametrize("name,definition,expected,sql,dax", CASES, ids=[c[0] for c in CASES])
def test_dax_matches_independent_value(name, definition, expected, sql, dax):
    assert DAX[name] == pytest.approx(expected(), rel=1e-9)


def test_generator_is_repeatable():
    first, errors_one = make_raw(simulate())
    second, errors_two = make_raw(simulate())
    assert errors_one == errors_two
    for name in first:
        assert first[name].equals(second[name]), name
