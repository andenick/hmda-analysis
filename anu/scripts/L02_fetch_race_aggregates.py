#!/usr/bin/env python3
"""
L02_fetch_race_aggregates.py -- national applicant-race aggregates from the CFPB API.

Pulls from the CFPB / FFIEC HMDA Data Browser aggregation API:
    https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations

The API requires a geography filter but accepts ALL states in one call and
returns one row per facet value -- a TRUE national total per request (values
come from the API; nothing is hand-summed or imputed).

For every activity year 2018-2024, fetches the count and dollar sum of loan
ORIGINATIONS (actions_taken=1) for each CFPB derived-race category.

Output: data/raw/race_allyears.csv
    year, race, application_count, loan_amount_sum

Standard library only -- no third-party dependencies.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from L01_fetch_state_aggregates import STATES, get_json, write_csv  # noqa: E402

OUT_DIR = HERE.parent / "data" / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "race_allyears.csv"

RACES = ["Asian", "Black or African American",
         "American Indian or Alaska Native",
         "Native Hawaiian or Other Pacific Islander", "White",
         "2 or more minority races", "Joint", "Free Form Text Only",
         "Race Not Available"]


def fetch_race() -> list[dict]:
    rows: list[dict] = []
    all_states = ",".join(STATES)
    for year in range(2018, 2025):
        payload = get_json({"years": year, "states": all_states,
                            "races": ",".join(RACES), "actions_taken": 1})
        aggs = (payload or {}).get("aggregations")
        if not aggs:
            print(f"  race {year}: 0 rows", flush=True)
            continue
        for agg in aggs:
            value = agg.get("races") or agg.get("race")
            if value is None:
                continue
            rows.append({
                "year": year,
                "race": value,
                "application_count": int(agg.get("count", 0)),
                "loan_amount_sum": float(agg.get("sum", 0.0)),
            })
        print(f"  race {year}: {len(aggs)} categories", flush=True)
    return rows


def main() -> int:
    print("=== L02: HMDA national race aggregates (CFPB API, 2018-2024) ===",
          flush=True)
    rows = fetch_race()
    write_csv(OUT_FILE, ["year", "race", "application_count", "loan_amount_sum"],
              rows)
    if not rows:
        print("ERROR: no rows fetched -- nothing written", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
