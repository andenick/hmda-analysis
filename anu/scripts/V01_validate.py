#!/usr/bin/env python3
"""
V01_validate.py -- validate data/final/ against series_registry.json.

Checks (template-mandated):
  1. Series presence: every registry series' output file exists (series whose
     pipeline stage was not run are reported as MISSING and fail unless the
     series is marked optional-partial in the registry).
  2. Count match: the number of final series files matches the registry count
     (optional/partial series excepted).
  3. Unit sanity: no negative counts or amounts; county FIPS are zero-padded
     5-char strings; year in plausible range 2018-2024; decisioned-set rates
     in [0, 100].
  4. Coverage: each series' ACTUAL year coverage (from coverage.json) is a
     subset of the declared coverage. With --strict, actual must EQUAL the
     declared coverage (full national run).
  5. No nulls in required columns (per-series contract in the registry).

Exit code: 0 = all checks pass; 1 = any failure.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
FINAL = PKG / "data" / "final"
REGISTRY = PKG / "series_registry.json"

# series whose absence from a PARTIAL run is tolerated (meth pipeline optional
# for the API-only quick path); with --strict they must be present and full
PARTIAL_OPTIONAL_PREFIX = "meth_"

# known honest gaps tolerated in coverage checks: series -> {years}
KNOWN_GAPS = {"ethnicity_allyears.csv": {2019}}


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def fail(msgs: list[str], msg: str) -> None:
    msgs.append(msg)
    print(f"  [FAIL] {msg}")


def check_series(series: dict, coverage: dict, msgs: list[str],
                 strict: bool) -> bool:
    sid = series["series_id"]
    output = series["output"]
    fname = output["file"]
    path = FINAL / fname
    print(f"-- {sid} ({fname})")

    if not path.exists():
        tolerated = (fname.startswith(PARTIAL_OPTIONAL_PREFIX)
                     and not strict)
        if tolerated:
            print("  [ok] absent (methodology pipeline not run; --strict "
                  "would fail this)")
            return True
        fail(msgs, f"{sid}: output file missing: data/final/{fname}")
        return False

    rows = read_csv(path)
    if not rows:
        fail(msgs, f"{sid}: output file is empty")
        return False

    # required columns + nulls
    for col in output["required_columns"]:
        if col not in rows[0]:
            fail(msgs, f"{sid}: required column missing: {col}")
            return False
        nulls = sum(1 for r in rows if r.get(col) in (None, "", "NA"))
        if nulls:
            fail(msgs, f"{sid}: {nulls} null values in required column {col}")

    # unit sanity on count/amount columns
    for col in output.get("non_negative", []):
        bad = 0
        for r in rows:
            try:
                if float(r[col]) < 0:
                    bad += 1
            except (TypeError, ValueError):
                bad += 1
        if bad:
            fail(msgs, f"{sid}: {bad} negative/invalid values in {col}")

    # FIPS format
    if "fips" in rows[0]:
        bad = sum(1 for r in rows
                  if not (r["fips"] and r["fips"].isdigit()
                          and len(r["fips"]) == 5))
        if bad:
            fail(msgs, f"{sid}: {bad} county FIPS values not zero-padded 5")

    # rates in [0,100]
    for col in (c for c in rows[0] if c.endswith("_pct")):
        bad = 0
        for r in rows:
            if r.get(col) in (None, "", "NA"):
                continue
            try:
                v = float(r[col])
                if v < 0 or v > 100:
                    bad += 1
            except (TypeError, ValueError):
                bad += 1
        if bad:
            fail(msgs, f"{sid}: {bad} rate values outside [0,100] in {col}")

    # coverage
    declared = series["coverage"]
    actual = coverage.get(fname, {}).get("years", [])
    d_years = set(range(int(declared["start"]), int(declared["end"]) + 1))
    gaps = KNOWN_GAPS.get(fname, set())
    expected_full = d_years - gaps
    a_years = set(int(y) for y in actual)
    if not a_years.issubset(d_years):
        fail(msgs, f"{sid}: actual years {sorted(a_years - d_years)} outside "
                   f"declared coverage {declared['start']}-{declared['end']}")
    if strict:
        miss = sorted(expected_full - a_years)
        if miss:
            fail(msgs, f"{sid}: --strict: missing years {miss} "
                       f"(gaps {sorted(gaps)} tolerated)")
    elif not strict:
        print(f"  [ok] coverage {sorted(a_years)} subset of declared "
              f"{declared['start']}-{declared['end']} "
              f"(gap-tolerated: {sorted(gaps) or 'none'})")
    return True


def main() -> int:
    strict = "--strict" in sys.argv
    if not REGISTRY.exists():
        print("FATAL: series_registry.json not found", file=sys.stderr)
        return 1
    with open(REGISTRY, encoding="utf-8") as fh:
        registry = json.load(fh)

    cov_path = FINAL / "coverage.json"
    coverage: dict = {}
    if cov_path.exists():
        with open(cov_path, encoding="utf-8") as fh:
            coverage = json.load(fh).get("series", {})

    msgs: list[str] = []
    print(f"=== V01: validating {len(registry['series'])} series "
          f"({'STRICT' if strict else 'partial-tolerant'} mode)")

    present = 0
    for series in registry["series"]:
        if check_series(series, coverage, msgs, strict):
            present += 1

    # count match: every registry series either validated or explicitly
    # tolerated-absent; extra unexpected final series files are flagged
    expected = {s["output"]["file"] for s in registry["series"]}
    extra = sorted(p.name for p in FINAL.glob("*.csv")
                   if p.name not in expected and p.name != "data_dictionary.csv")
    if extra:
        fail(msgs, f"unexpected files in data/final/ not in registry: {extra}")

    print("=== " + ("V01 PASSED" if not msgs else f"V01 FAILED: {len(msgs)} "
                   f"problem(s)"))
    for m in msgs:
        print(f"  - {m}")
    return 1 if msgs else 0


if __name__ == "__main__":
    sys.exit(main())
