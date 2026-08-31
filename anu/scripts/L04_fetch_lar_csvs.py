#!/usr/bin/env python3
"""
L04_fetch_lar_csvs.py -- download HMDA Loan/Application Register (LAR) CSV
files from the CFPB public data-browser CSV endpoint, one file per
(year, state). Feeds the loan-level methodology pipeline (P01/P02).

Endpoint (public, no key, gzip CSV):
    https://ffiec.cfpb.gov/v2/data-browser-api/view/csv?years=<YYYY>&states=<XX>

Each state-year file contains ALL loan-level records for that state and year
(every action_taken code -- originations, denials, withdrawals, ...), which is
what the R-methodology pipeline in P01 filters and aggregates.

SIZE WARNING: the full national LAR for 2019-2023 is ~60+ GB uncompressed.
This script is RESUMABLE at file granularity (skip files already on disk) and
accepts --states/--years filters so you can reproduce the pipeline for a
subset first:
    python L04_fetch_lar_csvs.py --states AK --years 2019     # smoke run
    python L04_fetch_lar_csvs.py                               # full national

NO FABRICATION: files are byte-for-byte what the endpoint returns; nothing is
modified, sampled, or synthesized.

Optional reporter-panel files: the R methodology joins the CFPB Reporter Panel
for institution attributes (respondent_name, assets, other_lender_code,
respondent_rssd). The panel is NOT served by this API. If you need full
fidelity, download {year}_public_panel_csv.* from the CFPB publication page
(https://ffiec.cfpb.gov/data-publication/) into data/raw/panel/ yourself.
P01 runs without the panel but then SKIPS (loudly, never silently) the bank
filters that depend on panel fields -- see dpr/D02_lar_r_methodology_dpr.md.

Standard library only -- no third-party dependencies.
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "data" / "raw"
LAR_DIR = RAW / "lar"
LAR_DIR.mkdir(parents=True, exist_ok=True)

CSV_API = "https://ffiec.cfpb.gov/v2/data-browser-api/view/csv"

DEFAULT_YEARS = [2019, 2020, 2021, 2022, 2023]  # methodology-pipeline window

STATES = ["AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
          "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
          "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY",
          "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX",
          "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR"]

RETRIES = 3
TIMEOUT = 600  # large files on slow links


def fetch_one(year: int, state: str) -> bool:
    """Download one (year, state) LAR CSV. Returns True on success."""
    out = LAR_DIR / f"{year}_{state}_lar.csv"
    if out.exists() and out.stat().st_size > 0:
        print(f"  {year} {state}: already on disk ({out.stat().st_size:,} B), skipped")
        return True
    params = urllib.parse.urlencode({"years": year, "states": state})
    url = f"{CSV_API}?{params}"
    tmp = out.with_suffix(".part")
    last_err = None
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, \
                    open(tmp, "wb") as fh:
                data = resp.read()
                # server may or may not gzip depending on header handling
                if data[:2] == b"\x1f\x8b":
                    import gzip
                    data = gzip.decompress(data)
                fh.write(data)
            tmp.replace(out)
            print(f"  {year} {state}: {out.stat().st_size:,} B")
            return True
        except Exception as exc:
            last_err = exc
            if tmp.exists():
                tmp.unlink()
            time.sleep(3 * (attempt + 1))
    print(f"  [WARN] {year} {state}: failed after {RETRIES} tries :: {last_err}",
          file=sys.stderr)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--states", nargs="*", default=STATES,
                    help="state codes to fetch (default: all 52)")
    ap.add_argument("--years", nargs="*", type=int, default=DEFAULT_YEARS,
                    help="activity years to fetch (default: 2019-2023)")
    args = ap.parse_args()

    print(f"=== L04: HMDA LAR state-year CSVs ({len(args.years)} years x "
          f"{len(args.states)} states) ===", flush=True)
    print("    SIZE WARNING: full set is ~60+ GB. Resume anytime; existing "
          "files are skipped.", flush=True)

    ok = fail = 0
    for year in args.years:
        for state in args.states:
            if fetch_one(year, state):
                ok += 1
            else:
                fail += 1
        print(f"  year {year} done: cumulative ok={ok} fail={fail}", flush=True)

    print(f"=== L04 done: {ok} ok, {fail} failed ===")
    if fail:
        print("Re-run to retry failures (resumable).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
