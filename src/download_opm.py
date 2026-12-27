"""REAL DATA: download OPM Federal Workforce Data and keep one agency's rows.

Source: https://data.opm.gov (public API, no login). Raw parquet files are large,
so they are cached in data/raw/opm/ (ignored by Git). The filtered extract in
data/processed/real/ is small and committed, so the dashboard works without
downloading anything.

Run:  python src/download_opm.py
"""
from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger("download_opm")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "opm"
OUT = ROOT / "data" / "processed" / "real"
API = "https://data.opm.gov/api/v1/files"
AGENCY = "SB"  # Small Business Administration
# Opening snapshot Dec 2024, then Jan 2025 - Oct 2026 (includes the deferred resignation period).
SNAPSHOT_MONTHS = [202412] + [202500 + m for m in range(1, 13)] + [202600 + m for m in range(1, 11)]
ACTION_MONTHS = SNAPSHOT_MONTHS[1:]  # hires and separations

# Original OPM column names are kept. Only columns the project uses are extracted.
COMMON = [
    "agency_code", "agency", "age_bracket", "length_of_service_years",
    "annualized_adjusted_basic_pay", "occupational_group", "occupational_category",
    "duty_station_state", "work_schedule", "supervisory_status",
    "education_level_bracket", "grade", "pay_plan_code", "appointment_type",
]
COLUMNS = {
    "employment": ["snapshot_yyyymm"] + COMMON,
    "accessions": ["personnel_action_effective_date_yyyymm", "accession_category"] + COMMON,
    "separations": ["personnel_action_effective_date_yyyymm", "separation_category",
                    "drp_indicator"] + COMMON,
}


def get(url: str, tries: int = 4) -> requests.Response:
    """GET with a short back-off so one network hiccup does not stop the run."""
    for attempt in range(1, tries + 1):
        try:
            response = requests.get(url, timeout=300, headers={"User-Agent": "portfolio-project"})
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            if attempt == tries:
                raise
            log.warning("Retry %s for %s (%s)", attempt, url, error)
            time.sleep(5 * attempt)
    raise RuntimeError("unreachable")


def current_versions(dataset: str) -> dict[int, int]:
    """Return {yyyymm: current version number} for a dataset."""
    payload = get(f"{API}/{dataset}?current=true").json()
    items = payload if isinstance(payload, list) else payload.get("data", payload.get("files", []))
    return {int(i["year"]) * 100 + int(i["month"]): int(i["version"]) for i in items}


def fetch_month(dataset: str, yyyymm: int, version: int) -> Path:
    """Download one monthly parquet file unless it is already cached."""
    target = RAW / f"{dataset}_{yyyymm}_{version}.parquet"
    if not target.exists():
        url = f"{API}/{dataset}/{yyyymm // 100}/{yyyymm % 100}/{version}/download"
        content = get(url).content
        if content[:4] != b"PAR1":
            raise ValueError(f"{url} did not return a parquet file")
        part = target.with_suffix(".part")
        part.write_bytes(content)
        part.replace(target)
        log.info("Downloaded %s (%.1f MB)", target.name, len(content) / 1e6)
    return target


def extract(dataset: str, months: list[int]) -> tuple[pd.DataFrame, list[dict]]:
    """Filter each monthly file to the agency. Rows are never de-duplicated:
    the data has no person ID, so identical rows can be different people."""
    versions = current_versions(dataset)
    frames, manifest = [], []
    for month in months:
        path = fetch_month(dataset, month, versions[month])
        frame = pd.read_parquet(path, columns=COLUMNS[dataset], filters=[("agency_code", "==", AGENCY)])
        frame.insert(0, "file_month", month)
        frames.append(frame)
        manifest.append({"dataset": dataset, "file_month": month, "version": versions[month],
                         "agency_rows": len(frame)})
    return pd.concat(frames, ignore_index=True), manifest


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    try:
        for dataset, months in (("employment", SNAPSHOT_MONTHS),
                                ("accessions", ACTION_MONTHS),
                                ("separations", ACTION_MONTHS)):
            frame, part = extract(dataset, months)
            manifest += part
            name = f"opm_sba_{dataset}.csv.gz"
            frame.to_csv(OUT / name, index=False, lineterminator="\n",
                         compression={"method": "gzip", "mtime": 0})
            log.info("Wrote %s: %s rows", name, len(frame))
    except (requests.RequestException, ValueError, KeyError) as error:
        log.error("Download failed: %s", error)
        return 1
    info = {"source": "https://data.opm.gov", "agency_code": AGENCY,
            "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "files": manifest}
    (OUT / "opm_manifest.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
