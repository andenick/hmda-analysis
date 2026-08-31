#!/usr/bin/env python3
"""
L01_fetch_state_aggregates.py -- HMDA state-level aggregates from the CFPB API.

Pulls directly from the CFPB / FFIEC HMDA Data Browser aggregation API:
    https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations

For every activity year 2018-2024 and every state (50 states + DC + PR),
fetches the count and dollar sum of loan ORIGINATIONS (actions_taken=1).

Output: data/raw/state_level_allyears.csv
    year, state_code, application_count, loan_amount_sum

"application_count" = records with actions_taken=1 (loan originated). This is
the honest, directly-aggregated quantity the deployed dashboard reports; the
build deliberately does NOT compute approval/denial rates at this stage (see
anu/dpr/D03_denial_rate_definition_dpr.md).

NO FABRICATION: only values the API returns are written. A failed/empty API
response for a (year, state) is skipped and reported, never imputed.

Standard library only -- no third-party dependencies.
"""
from __future__ import annotations

import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
OUT_DIR = PKG / "data" / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT_DIR / "state_level_allyears.csv"

API = "https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations"
YEARS = list(range(2018, 2025))  # 2018..2024 = API-served window (2025 not yet published)

STATES = ["AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
          "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
          "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY",
          "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX",
          "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR"]

RETRIES = 4
TIMEOUT = 60


def get_json(params: dict, retries: int = RETRIES):
    """GET the aggregation API with linear backoff. Returns parsed JSON or None."""
    url = API + "?" + urllib.parse.urlencode(params, safe=",")
    last_err = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # transient: backoff and retry
            last_err = exc
            time.sleep(2 * (attempt + 1))
    print(f"    [WARN] failed after {retries} tries: {url[:120]} :: {last_err}",
          file=sys.stderr)
    return None


def fetch_state_level() -> list[dict]:
    rows: list[dict] = []
    for year in YEARS:
        got = 0
        # one small request per state keeps responses tiny and cache-friendly
        for state in STATES:
            payload = get_json({"years": year, "states": state, "actions_taken": 1})
            aggs = (payload or {}).get("aggregations")
            if not aggs:
                continue
            agg = aggs[0]
            rows.append({
                "year": year,
                "state_code": state,
                "application_count": int(agg.get("count", 0)),
                "loan_amount_sum": float(agg.get("sum", 0.0)),
            })
            got += 1
        print(f"  state_level {year}: {got}/{len(STATES)} states", flush=True)
    return rows


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  -> wrote {path.name}: {len(rows):,} rows")


def main() -> int:
    print("=== L01: HMDA state aggregates (CFPB API, 2018-2024) ===", flush=True)
    rows = fetch_state_level()
    write_csv(OUT_FILE, ["year", "state_code", "application_count", "loan_amount_sum"],
              rows)
    years = sorted({r["year"] for r in rows})
    print(f"  years covered: {years}")
    if not rows:
        print("ERROR: no rows fetched -- nothing written", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
