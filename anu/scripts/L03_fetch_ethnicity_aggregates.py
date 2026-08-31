#!/usr/bin/env python3
"""
L03_fetch_ethnicity_aggregates.py -- national applicant-ethnicity aggregates
from the CFPB API. RESUMABLE.

Pulls from the CFPB / FFIEC HMDA Data Browser aggregation API (same national
facet trick as L02: all states in one call, one row per facet value).

For every activity year 2018-2024, fetches the count and dollar sum of loan
ORIGINATIONS (actions_taken=1) for each CFPB derived-ethnicity category.

Output: data/raw/ethnicity_allyears.csv
    year, ethnicity, application_count, loan_amount_sum

RESUMABLE: years already present in the output file are skipped, so a
throttled/failed year can be backfilled by simply re-running this script.
KNOWN HONEST GAP: in the reference build the CFPB API persistently 503'd the
2019 all-states ethnicity query (8 retries exhausted). 2019 ethnicity is
therefore allowed to be absent; it is recorded as missing, never imputed.
V01 tolerates the declared 2019 gap for this series only.

Standard library only -- no third-party dependencies.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from L01_fetch_state_aggregates import STATES, get_json  # noqa: E402

OUT_DIR = HERE.parent / "data" / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "ethnicity_allyears.csv"

HEADER = ["year", "ethnicity", "application_count", "loan_amount_sum"]

ETHNICITIES = ["Hispanic or Latino", "Not Hispanic or Latino", "Joint",
               "Free Form Text Only", "Ethnicity Not Available"]

# Year the reference build could not fetch (API 503s). Kept as a KNOWN gap:
# the year is attempted, and its absence is tolerated by V01.
KNOWN_GAP_YEARS = {2019}


def existing_years(path: Path) -> set[int]:
    if not path.exists():
        return set()
    years: set[int] = set()
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                years.add(int(row["year"]))
            except (ValueError, KeyError, TypeError):
                continue
    return years


def main() -> int:
    print("=== L03: HMDA national ethnicity aggregates (CFPB API, 2018-2024) ===",
          flush=True)
    done = existing_years(OUT_FILE)
    if done:
        print(f"  resumable: years already on disk {sorted(done)} -- refetching "
              f"only missing years")
    rows: list[dict] = []
    all_states = ",".join(STATES)
    for year in range(2018, 2025):
        if year in done:
            print(f"  ethnicity {year}: already present, skipped")
            continue
        payload = get_json({"years": year, "states": all_states,
                            "ethnicities": ",".join(ETHNICITIES),
                            "actions_taken": 1})
        aggs = (payload or {}).get("aggregations")
        if not aggs:
            note = "  [known gap year -- absence tolerated]" if year in KNOWN_GAP_YEARS else ""
            print(f"  ethnicity {year}: 0 rows{note}", flush=True)
            continue
        for agg in aggs:
            value = agg.get("ethnicities") or agg.get("ethnicity")
            if value is None:
                continue
            rows.append({
                "year": year,
                "ethnicity": value,
                "application_count": int(agg.get("count", 0)),
                "loan_amount_sum": float(agg.get("sum", 0.0)),
            })
        print(f"  ethnicity {year}: {len(aggs)} categories", flush=True)

    # merge with any existing rows (resume case)
    existing: list[dict] = []
    if OUT_FILE.exists():
        with open(OUT_FILE, newline="", encoding="utf-8") as fh:
            existing = [dict(r) for r in csv.DictReader(fh)]
    merged = existing + rows
    merged.sort(key=lambda r: (int(r["year"]), str(r["ethnicity"])))

    with open(OUT_FILE, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER)
        writer.writeheader()
        for r in merged:
            writer.writerow({
                "year": int(r["year"]),
                "ethnicity": r["ethnicity"],
                "application_count": int(float(r["application_count"])),
                "loan_amount_sum": float(r["loan_amount_sum"]),
            })
    print(f"  -> wrote {OUT_FILE.name}: {len(merged):,} rows total "
          f"(+{len(rows)} new)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
