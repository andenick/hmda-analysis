#!/usr/bin/env python3
"""
P01_construct_lar_panel.py -- loan-level R-methodology pipeline.

Processes the state-year LAR CSVs downloaded by L04 into the canonical
R-methodology aggregation panel plus a denial aggregate, per activity year.

This is a faithful port of the project's comprehensive HMDA processor
("exact R methodology replication"). The methodology (see
anu/dpr/D02_lar_r_methodology_dpr.md) is:

  FILTERS (per chunk)
    - action_taken in {1, 6}                (origination, purchased loan)
    - loan_purpose != 4                     (exclude "other" purposes)
    - state_code not in {PR, VI, AS}        (exclude territories)
    - county_code < 57000                   (exclude territory county codes)
    - drop rows with invalid loan_amount

  DERIVED COLUMNS
    - BILow:  applicant income <  50% of MSA/MD median family income
    - BIMod:  50% <= income < 80% of MSA/MD median family income
    - TILow:  tract_to_msa_income_percentage < 50
    - TIMod:  50 <= tract_to_msa_income_percentage < 80
    - race2:  CFPB derived_race recoded to
              White | Asian | Black | Indigenous | Other | NotAvail
    - is_orig (action_taken == 1), is_purch (action_taken == 6)

  FINAL AGGREGATION (per year)
    - group by (activity_year, county, lei, race2, state, agency_code,
      respondent_rssd, respondent_name, assets, other_lender_code)
    - for each income subset in {All, BILow, BIMod, TILow, TIMod}:
        HL_Loan_Orig_<S>, HL_Loan_Purch_<S>, HL_Amt_Orig_<S>
    - bank filters (require the Reporter Panel):
        other_lender_code == 0, agency_code in {1,2,3,9},
        exclude institutions with "credit union" in the name

  DENIAL PASS (this package's honest addition, same geography/purpose filters)
    - denied = action_taken == 3, aggregated long-form by
      (activity_year, state, county, race2, income_subset)
    - used by P02 to compute decisioned-set denial rates
      (see dpr/D03_denial_rate_definition_dpr.md)

OUTPUTS (data/processed/)
    {year}_hmda_final_aggregated.csv   -- the canonical HL_* panel
    {year}_denial_aggregates.csv       -- long-form denied counts
    p01_run_manifest.json              -- what ran, what was skipped, and why

PANEL OPTIONALITY: without data/raw/panel/{year}_public_panel_csv.csv the
respondent columns are missing and the panel-dependent bank filters are
SKIPPED WITH A LOUD WARNING (recorded in the manifest) -- never silently.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
RAW_LAR = PKG / "data" / "raw" / "lar"
RAW_PANEL = PKG / "data" / "raw" / "panel"
OUT = PKG / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

CHUNK = 50_000

CONFIG = {
    "filters": {
        "action_taken_values": ["1", "6"],   # origination, purchase
        "denied_action": "3",
        "exclude_loan_purpose": "4",
        "exclude_territories": ["PR", "VI", "AS"],
        "max_county_code": 57000,            # >= is territory, excluded
    },
    "income_thresholds": {"BILow": 0.5, "BIMod": 0.8, "TILow": 50, "TIMod": 80},
    "race_mapping": {
        "White": "White",
        "Asian": "Asian",
        "Black or African American": "Black",
        "Native Hawaiian or Other Pacific Islander": "Indigenous",
        "American Indian or Alaska Native": "Indigenous",
        "Race Not Available": "NotAvail",
        "Free Form Text Only": "NotAvail",
        "Joint": "Other",
        "2 or more minority races": "Other",
    },
    "bank_filters": {
        "other_lender_code": "0",
        "agency_codes": ["1", "2", "3", "9"],
        "exclude_credit_unions": True,
    },
    "income_subsets": ["All", "BILow", "BIMod", "TILow", "TIMod"],
}

GROUP_COLS = ["activity_year", "county_code", "lei", "race2", "state_code",
              "agency_code", "respondent_rssd", "respondent_name", "assets",
              "other_lender_code"]


def load_panel(year: int) -> pd.DataFrame | None:
    """Load the Reporter Panel if the user downloaded it (optional)."""
    candidates = sorted(RAW_PANEL.glob(f"{year}_public_panel_csv*"))
    if not candidates:
        return None
    panel = pd.read_csv(candidates[0], dtype=str)
    if "activity_year" not in panel.columns:
        panel["activity_year"] = str(year)
    if panel.duplicated(["lei", "activity_year"]).any():
        raise pd.errors.MergeError("Reporter Panel requires a unique (lei, activity_year) key")
    return panel


def transform_chunk(chunk: pd.DataFrame, panel: pd.DataFrame | None,
                    year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply filters + derived columns. Returns (r_set, denied_set)."""
    df = chunk
    agency_from_lar = "agency_code" in df.columns
    if panel is not None:
        df = df.merge(panel, on=["lei", "activity_year"], how="left",
                      suffixes=("", "_pp"))
    else:
        for col in ("respondent_rssd", "respondent_name", "assets",
                    "other_lender_code"):
            if col not in df.columns:
                df[col] = np.nan
    # the data-browser CSV export does NOT carry agency_code (it is a
    # reporter attribute); it exists in the national flat files and in the
    # Reporter Panel. Without either, the agency bank filter cannot apply.
    if "agency_code" not in df.columns:
        df["agency_code"] = np.nan
        agency_available = False
    else:
        agency_available = agency_from_lar or panel is not None

    f = CONFIG["filters"]

    # geography/purpose filters common to both passes
    base = df[(~df["state_code"].isin(f["exclude_territories"])) &
              (df["loan_purpose"] != f["exclude_loan_purpose"])].copy()

    county_num = pd.to_numeric(base["county_code"], errors="coerce")
    base = base[~(county_num >= f["max_county_code"]).fillna(False)]
    # records with a missing county code have no valid geography key:
    # dropped from geography-keyed outputs (counted, never zero-filled).
    # (The reference workspace build retained them as "00nan" rows -- an
    # artifact this package deliberately does not replicate; see dpr/D02.)
    n_missing_county = int(county_num.isna().sum())
    base = base[county_num.notna()]

    # numeric + derived columns (R formulas)
    base["income_num"] = pd.to_numeric(base["income"], errors="coerce")
    base["msa_med"] = pd.to_numeric(
        base["ffiec_msa_md_median_family_income"], errors="coerce")
    base["tract_pct"] = pd.to_numeric(
        base["tract_to_msa_income_percentage"], errors="coerce")
    t = CONFIG["income_thresholds"]
    base["All"] = True
    base["BILow"] = base["income_num"] < (t["BILow"] * base["msa_med"] / 1000.0)
    base["BIMod"] = (~base["BILow"]) & (
        base["income_num"] < (t["BIMod"] * base["msa_med"] / 1000.0))
    base["TILow"] = base["tract_pct"] < t["TILow"]
    base["TIMod"] = (~base["TILow"]) & (base["tract_pct"] < t["TIMod"])

    base["loan_amount_num"] = pd.to_numeric(base["loan_amount"], errors="coerce")
    base = base.dropna(subset=["loan_amount_num"])

    mapping = CONFIG["race_mapping"]
    base["race2"] = base["derived_race"].map(lambda v: mapping.get(v, v))
    base["is_orig"] = base["action_taken"] == "1"
    base["is_purch"] = base["action_taken"] == "6"

    r_set = base[base["action_taken"].isin(f["action_taken_values"])].copy()
    # Preserve the legacy combined total for reference and expose both components.
    r_set["orig_usd"] = r_set["loan_amount_num"].where(r_set["is_orig"], 0)
    r_set["purch_usd"] = r_set["loan_amount_num"].where(r_set["is_purch"], 0)
    denied = base[base["action_taken"] == f["denied_action"]].copy()
    return r_set, denied, agency_available, n_missing_county


def _apply_bank_filters(df: pd.DataFrame, bank_fields_available: dict) \
        -> pd.DataFrame:
    """Apply every bank filter whose inputs are actually available.
    Unavailable filters are skipped -- the caller records this loudly."""
    bf = CONFIG["bank_filters"]
    if bank_fields_available["agency_code"]:
        df = df[df["agency_code"].isin(bf["agency_codes"])]
    if bank_fields_available["other_lender_code"]:
        df = df[df["other_lender_code"] == bf["other_lender_code"]]
    if bf["exclude_credit_unions"] and bank_fields_available["respondent_name"]:
        df = df[~((df["agency_code"] == "9") &
                  df["respondent_name"].str.lower()
                  .str.contains("credit union", na=False))]
    return df


def aggregate_r_set(partials_by_subset: dict[str, list[pd.DataFrame]],
                    bank_fields_available: dict) -> pd.DataFrame:
    """Combine per-chunk partials per income subset, outer-merge the subsets
    (original R multiple left_join), fill NAs with 0, then apply bank filters,
    renames and FIPS zero-padding -- in the original order."""
    merged: pd.DataFrame | None = None
    for subset in CONFIG["income_subsets"]:
        partials = partials_by_subset.get(subset, [])
        if not partials:
            continue
        combined = pd.concat(partials, ignore_index=True, sort=False)
        g = combined.groupby(GROUP_COLS, dropna=False).agg(
            is_orig=("is_orig", "sum"), is_purch=("is_purch", "sum"),
            orig_usd=("orig_usd", "sum"), purch_usd=("purch_usd", "sum"),
            loan_amount_num=("loan_amount_num", "sum")).reset_index()
        g = g.rename(columns={
            "is_orig": f"HL_Loan_Orig_{subset}",
            "is_purch": f"HL_Loan_Purch_{subset}",
            "loan_amount_num": f"HL_Amt_Orig_{subset}",
            "orig_usd": f"HL_Amt_OrigOnly_{subset}",
            "purch_usd": f"HL_Amt_Purch_{subset}",
        })
        merged = g if merged is None else merged.merge(
            g, on=GROUP_COLS, how="outer")

    # Every output has the same columns, even in an empty year or income subset.
    metric_cols = [f"HL_{metric}_{s}" for s in CONFIG["income_subsets"]
                   for metric in ("Loan_Orig", "Loan_Purch", "Amt_Orig",
                                  "Amt_OrigOnly", "Amt_Purch")]
    if merged is None:
        merged = pd.DataFrame(columns=GROUP_COLS)
    merged = merged.reindex(columns=GROUP_COLS + metric_cols, fill_value=0)
    merged[metric_cols] = merged[metric_cols].fillna(0)

    # bank filters -- panel-dependent parts are SKIPPED (never silent) when
    # the Reporter Panel was not supplied
    merged = _apply_bank_filters(merged, bank_fields_available)

    merged = merged.rename(columns={
        "respondent_rssd": "id_rssd", "lei": "hmda_lender_id",
        "respondent_name": "inst_name", "county_code": "fips"})
    merged["fips"] = merged["fips"].astype(str).str.zfill(5)
    merged = merged.dropna(subset=["fips", "hmda_lender_id"])
    merged = merged[merged["fips"].str.len() >= 5]
    return merged


def aggregate_denials(denied_frames: list[pd.DataFrame],
                      bank_fields_available: dict) -> pd.DataFrame:
    """Long-form denied counts by geography x race2 x income subset.

    The SAME bank filters as the HL panel are applied, for whichever inputs
    are actually available, so decisioned-set rates in P02 compare like
    with like."""
    if not denied_frames:
        return pd.DataFrame(columns=["activity_year", "state_code", "fips",
                                     "race2", "income_subset", "denied_count"])
    rows: list[pd.DataFrame] = []
    for subset in CONFIG["income_subsets"]:
        sel = [df.assign(_s="All") if subset == "All" else df[df[subset]].assign(_s=subset)
               for df in denied_frames]
        d = pd.concat(sel, ignore_index=True, sort=False)
        d = _apply_bank_filters(d, bank_fields_available)
        d["fips"] = d["county_code"].astype(str).str.zfill(5)
        g = d.groupby(["activity_year", "state_code", "fips", "race2", "_s"],
                      dropna=False).size().reset_index(name="denied_count")
        rows.append(g)
    out = pd.concat(rows, ignore_index=True)
    out = out.rename(columns={"_s": "income_subset"})
    out = out[out["fips"].str.len() >= 5]
    return out


def process_year(year: int, lar_files: list[Path]) -> dict:
    print(f"--- year {year}: {len(lar_files)} state files")
    panel = load_panel(year)
    panel_available = panel is not None
    if not panel_available:
        print(f"    [WARN] no Reporter Panel for {year}: respondent columns "
              "empty; other_lender_code / credit-union bank filters SKIPPED "
              "(recorded in manifest)")

    hl_partials: dict[str, list[pd.DataFrame]] = {s: [] for s in
                                                  CONFIG["income_subsets"]}
    denied_frames: list[pd.DataFrame] = []
    rows_in = rows_r = rows_denied = 0
    agency_available = False
    rows_missing_county = 0

    for lar_file in lar_files:
        for chunk in pd.read_csv(lar_file, dtype=str, chunksize=CHUNK,
                                 low_memory=False):
            rows_in += len(chunk)
            r_set, denied, agency_ok, n_missing = transform_chunk(chunk, panel, year)
            agency_available = agency_available or agency_ok
            rows_missing_county += n_missing
            rows_r += len(r_set)
            rows_denied += len(denied)

            for subset in CONFIG["income_subsets"]:
                if subset == "All":
                    subset_df = r_set
                else:
                    subset_df = r_set[r_set[subset]]
                if len(subset_df):
                    hl_partials[subset].append(
                        subset_df.groupby(GROUP_COLS, dropna=False).agg(
                            is_orig=("is_orig", "sum"),
                            is_purch=("is_purch", "sum"),
                            orig_usd=("orig_usd", "sum"),
                            purch_usd=("purch_usd", "sum"),
                            loan_amount_num=("loan_amount_num", "sum")
                        ).reset_index())
            if len(denied):
                denied_frames.append(denied)

    bank_fields_available = {
        "agency_code": agency_available,
        "other_lender_code": panel_available,
        "respondent_name": panel_available,
    }
    if not agency_available:
        print("    [WARN] agency_code unavailable in this LAR variant and no "
              "panel: agency bank filter SKIPPED (recorded in manifest)")

    panel_df = aggregate_r_set(hl_partials, bank_fields_available)
    denial_df = aggregate_denials(denied_frames, bank_fields_available)

    panel_file = OUT / f"{year}_hmda_final_aggregated.csv"
    denial_file = OUT / f"{year}_denial_aggregates.csv"
    panel_df.to_csv(panel_file, index=False)
    denial_df.to_csv(denial_file, index=False)
    print(f"    HL panel rows : {len(panel_df):,} -> {panel_file.name}")
    print(f"    denial rows   : {len(denial_df):,} -> {denial_file.name}")

    return {
        "year": year,
        "lar_files": [f.name for f in lar_files],
        "rows_read": rows_in,
        "rows_r_set": rows_r,
        "rows_denied": rows_denied,
        "rows_missing_county_code_dropped": rows_missing_county,
        "hl_panel_rows": int(len(panel_df)),
        "denial_rows": int(len(denial_df)),
        "panel_used": panel_available,
        "bank_filters_applied": bank_fields_available,
    }


def main() -> int:
    years: dict[int, list[Path]] = {}
    for f in sorted(RAW_LAR.glob("*_lar.csv")):
        try:
            year = int(f.name.split("_")[0])
        except ValueError:
            continue
        years.setdefault(year, []).append(f)

    if not years:
        print("ERROR: no LAR CSVs under data/raw/lar/ -- run L04 first "
              "(e.g. `python scripts/L04_fetch_lar_csvs.py --states AK "
              "--years 2019` for a smoke run)", file=sys.stderr)
        return 1

    manifest = {"run_at": datetime.now(timezone.utc).isoformat(),
                "config": CONFIG, "years": {}}
    for year in sorted(years):
        manifest["years"][str(year)] = process_year(year, years[year])

    with open(OUT / "p01_run_manifest.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    print(f"=== P01 done: {len(years)} years; manifest written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
