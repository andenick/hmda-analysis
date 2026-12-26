#!/usr/bin/env python3
"""
P03_harmonise.py -- harmonise all built series into data/final/.

Reads the raw API aggregates (data/raw/) and the methodology tables
(data/processed/) and writes the FINAL, site-contract outputs:

  data/final/state_level_allyears.csv    year, state_code, application_count,
                                         loan_amount_sum (CFPB API, 2018-2024)
  data/final/race_allyears.csv           race column renamed derived_race
                                         (site drop-in compatibility)
  data/final/ethnicity_allyears.csv      as fetched (2019 may be absent:
                                         honest gap, never imputed)
  data/final/meth_lar_panel.csv          the per-year HL_* methodology panels,
                                         concatenated (All + income subsets)
  data/final/meth_{state_level,county_level,race_analysis,income_analysis,
                   lender_rankings}.csv   dashboard tables (P02)

Also writes:
  data/final/data_dictionary.csv         one row per output column
  data/final/coverage.json               ACTUAL coverage per series (what ran)
  data/final/SHA256SUMS.txt              checksums of every final file

No values are altered: FIPS codes are zero-padded to 5 (formatting only),
`race` is renamed (name only). Nothing is imputed or estimated.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
RAW = PKG / "data" / "raw"
PROC = PKG / "data" / "processed"
FINAL = PKG / "data" / "final"
FINAL.mkdir(parents=True, exist_ok=True)

DICTIONARY: list[tuple[str, str, str]] = [
    ("state_level_allyears.csv", "year", "HMDA activity year (CFPB API)"),
    ("state_level_allyears.csv", "state_code", "USPS state code (52 incl. DC, PR)"),
    ("state_level_allyears.csv", "application_count",
     "Originated loans (actions_taken=1), direct API aggregate"),
    ("state_level_allyears.csv", "loan_amount_sum",
     "Sum of loan_amount for originated loans, nominal USD"),
    ("race_allyears.csv", "year", "HMDA activity year (CFPB API)"),
    ("race_allyears.csv", "derived_race", "CFPB derived applicant race category"),
    ("race_allyears.csv", "application_count",
     "Originated loans (actions_taken=1), national, direct API aggregate"),
    ("race_allyears.csv", "loan_amount_sum", "Nominal USD sum of loan amounts"),
    ("ethnicity_allyears.csv", "year", "HMDA activity year (CFPB API)"),
    ("ethnicity_allyears.csv", "ethnicity", "CFPB derived applicant ethnicity"),
    ("ethnicity_allyears.csv", "application_count",
     "Originated loans (actions_taken=1), national, direct API aggregate"),
    ("ethnicity_allyears.csv", "loan_amount_sum", "Nominal USD sum of loan amounts"),
    ("meth_lar_panel.csv", "activity_year", "HMDA activity year (LAR file)"),
    ("meth_lar_panel.csv", "fips", "County FIPS code, zero-padded 5"),
    ("meth_lar_panel.csv", "hmda_lender_id", "Lender LEI"),
    ("meth_lar_panel.csv", "race2", "Derived race recoded: White/Asian/Black/"
     "Indigenous/Other/NotAvail"),
    ("meth_lar_panel.csv", "HL_Loan_Orig_<S>", "Originated count, income subset "
     "S in {All,BILow,BIMod,TILow,TIMod}"),
    ("meth_lar_panel.csv", "HL_Loan_Purch_<S>", "Purchased-loan count, subset S"),
    ("meth_lar_panel.csv", "HL_Amt_Orig_<S>", "Legacy combined USD, actions 1 + 6, subset S"),
    ("meth_lar_panel.csv", "HL_Amt_OrigOnly_<S>", "Origination USD, action 1, subset S"),
    ("meth_lar_panel.csv", "HL_Amt_Purch_<S>", "Purchase USD, action 6, subset S"),
    ("meth_state_level.csv", "origination_count",
     "action_taken=1 under R-methodology filters"),
    ("meth_state_level.csv", "purchase_count", "action_taken=6, same filters"),
    ("meth_state_level.csv", "denied_count", "action_taken=3, same filters"),
    ("meth_state_level.csv", "decisioned_count", "origination_count + denied_count"),
    ("meth_state_level.csv", "origination_rate_pct",
     "origination_count / decisioned_count * 100"),
    ("meth_state_level.csv", "denial_rate_pct",
     "denied_count / decisioned_count * 100"),
    ("meth_state_level.csv", "loan_amount_sum", "Legacy combined USD, actions 1 + 6 (All subset)"),
    ("meth_state_level.csv", "institution_count",
     "Distinct LEIs with >=1 origination"),
    ("meth_county_level.csv", "fips", "County FIPS5"),
    ("meth_county_level.csv", "denial_rate_pct", "denied/decisioned*100 (county)"),
    ("meth_race_analysis.csv", "race2", "Recoded derived race"),
    ("meth_income_analysis.csv", "income_subset",
     "All/BILow/BIMod/TILow/TIMod (R-methodology income bins)"),
    ("meth_lender_rankings.csv", "inst_name",
     "Institution name from Reporter Panel (empty if no panel supplied)"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    print("=== P03: harmonise -> data/final/")
    coverage: dict[str, dict] = {}

    # ---- API-path series ----
    api_files = {
        "state_level_allyears.csv": RAW / "state_level_allyears.csv",
        "race_allyears.csv": RAW / "race_allyears.csv",
        "ethnicity_allyears.csv": RAW / "ethnicity_allyears.csv",
    }
    for name, src in api_files.items():
        if not src.exists():
            print(f"  [skip] {src.name} not fetched (run L01/L02/L03)")
            continue
        df = pd.read_csv(src, dtype={"state_code": str})
        if name == "race_allyears.csv":
            df = df.rename(columns={"race": "derived_race"})
        df.to_csv(FINAL / name, index=False)
        years = sorted(df["year"].unique().tolist())
        coverage[name] = {"years": years, "rows": int(len(df))}
        print(f"  -> {name}: {len(df):,} rows, years {years[0]}-{years[-1]}")

    # ---- methodology series ----
    panels = sorted(PROC.glob("*_hmda_final_aggregated.csv"))
    if panels:
        merged = pd.concat(
            [pd.read_csv(p, dtype={"fips": str, "state_code": str,
                                   "agency_code": str}) for p in panels],
            ignore_index=True)
        merged.to_csv(FINAL / "meth_lar_panel.csv", index=False)
        yrs = sorted(int(y) for y in merged["activity_year"].unique())
        coverage["meth_lar_panel.csv"] = {"years": yrs, "rows": int(len(merged))}
        print(f"  -> meth_lar_panel.csv: {len(merged):,} rows, years {yrs}")

    for name in ("meth_state_level.csv", "meth_county_level.csv",
                 "meth_race_analysis.csv", "meth_income_analysis.csv",
                 "meth_lender_rankings.csv"):
        src = PROC / name
        if not src.exists():
            print(f"  [skip] {name} not built (run P01+P02)")
            continue
        df = pd.read_csv(src, dtype={"fips": str, "state_code": str})
        if "fips" in df.columns:
            df["fips"] = df["fips"].astype(str).str.zfill(5)
        df.to_csv(FINAL / name, index=False)
        yrs = sorted(df["activity_year"].unique().tolist()) \
            if "activity_year" in df.columns else []
        coverage[name] = {"years": yrs, "rows": int(len(df))}
        print(f"  -> {name}: {len(df):,} rows")

    # ---- data dictionary ----
    dict_df = pd.DataFrame(DICTIONARY,
                           columns=["file", "column", "description"])
    dict_df.to_csv(FINAL / "data_dictionary.csv", index=False)

    # ---- coverage manifest (ACTUAL coverage of this run) ----
    with open(FINAL / "coverage.json", "w", encoding="utf-8") as fh:
        json.dump({"generated_at": datetime.now(timezone.utc).isoformat(),
                   "series": coverage}, fh, indent=2)

    # ---- checksums ----
    final_files = sorted(p for p in FINAL.iterdir()
                         if p.is_file() and p.suffix in {".csv"}
                         and p.name != "SHA256SUMS.txt")
    with open(FINAL / "SHA256SUMS.txt", "w", encoding="utf-8") as fh:
        for p in final_files:
            fh.write(f"{sha256(p)}  {p.name}\n")
    print(f"  -> data_dictionary.csv, coverage.json, SHA256SUMS.txt "
          f"({len(final_files)} data files)")
    print("=== P03 done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
