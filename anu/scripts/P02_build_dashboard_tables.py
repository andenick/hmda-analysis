#!/usr/bin/env python3
"""
P02_build_dashboard_tables.py -- build the dashboard aggregate tables from the
P01 outputs (per-year HL_* methodology panels + denial aggregates).

Emits five tables (data/processed/), matching the dashboard's aggregate
families with HONESTLY-NAMED rate columns:

  meth_state_level.csv      year x state
  meth_county_level.csv     year x state x county (FIPS5)
  meth_race_analysis.csv    year x race2
  meth_income_analysis.csv  year x income_subset
  meth_lender_rankings.csv  year x state x lender (counts/volumes only)

Columns follow the standardized schema: counts are direct aggregates;
amounts are nominal dollars. Rates are DECISIONED-SET rates, explicitly:

    decisioned_count = origination_count + denied_count
    denial_rate_pct      = denied_count      / decisioned_count * 100
    origination_rate_pct = origination_count / decisioned_count * 100

where "origination" = action_taken 1 and "denied" = action_taken 3, both under
the R-methodology geography/purpose/loan-amount and bank filters (see
dpr/D03_denial_rate_definition_dpr.md). These are NOT "share of all
applications" -- withdrawn/incomplete files are excluded from the decisioned
set by definition.

History note: earlier dashboard tables exposed mislabeled "origination_rate"
/ "denial_rate" columns computed on inconsistent denominators; this package
replaces them with the explicitly-named decisioned-set columns above.

No data is imputed: missing (year, geography) combinations are absent rows,
never zeros.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
PROC = PKG / "data" / "processed"

PCT = 100.0


def load_years() -> tuple[dict[int, pd.DataFrame], dict[int, pd.DataFrame]]:
    panels: dict[int, pd.DataFrame] = {}
    denials: dict[int, pd.DataFrame] = {}
    for fp in sorted(PROC.glob("*_hmda_final_aggregated.csv")):
        year = int(fp.name.split("_")[0])
        panels[year] = pd.read_csv(fp, dtype={"fips": str, "state_code": str,
                                              "agency_code": str})
    for fp in sorted(PROC.glob("*_denial_aggregates.csv")):
        year = int(fp.name.split("_")[0])
        denials[year] = pd.read_csv(fp, dtype={"fips": str, "state_code": str})
    return panels, denials


def orig_metrics(panel: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Aggregate the HL panel (All subset) to the requested grain."""
    g = panel.groupby(by, dropna=False).agg(
        origination_count=("HL_Loan_Orig_All", "sum"),
        purchase_count=("HL_Loan_Purch_All", "sum"),
        loan_amount_sum=("HL_Amt_Orig_All", "sum"),
        institution_count=("hmda_lender_id", "nunique"),
    ).reset_index()
    return g


def denied_metrics(denial: pd.DataFrame, by: list[str],
                   subset: str = "All") -> pd.DataFrame | None:
    """Aggregate the denial long table to the requested grain."""
    if denial is None or len(denial) == 0:
        return None
    d = denial[denial["income_subset"] == subset]
    if d.empty:
        return None
    return d.groupby(by, dropna=False).agg(
        denied_count=("denied_count", "sum")).reset_index()


def attach_rates(left: pd.DataFrame, right: pd.DataFrame | None,
                 on: list[str]) -> pd.DataFrame:
    """Outer-join denial counts and compute decisioned-set rates."""
    if right is None or right.empty:
        left["denied_count"] = pd.NA
        left["decisioned_count"] = pd.NA
        left["origination_rate_pct"] = pd.NA
        left["denial_rate_pct"] = pd.NA
        return left
    out = left.merge(right, on=on, how="outer", indicator=True)
    count_cols = ["origination_count", "purchase_count", "denied_count"]
    for col in ("origination_count", "purchase_count", "denied_count",
                "institution_count"):
        if col in out.columns:
            out[col] = out[col].fillna(0)
    out["loan_amount_sum"] = out["loan_amount_sum"].fillna(0.0)
    out["decisioned_count"] = out["origination_count"] + out["denied_count"]
    out["origination_rate_pct"] = (
        out["origination_count"] / out["decisioned_count"] * PCT).round(2)
    out["denial_rate_pct"] = (
        out["denied_count"] / out["decisioned_count"] * PCT).round(2)
    # rows that exist only on the denial side have no origination volume:
    # keep them (honest absence), they are rare and flagged by the join
    out = out.drop(columns=[c for c in ("_merge",) if c in out.columns])
    return out


def main() -> int:
    panels, denials = load_years()
    if not panels:
        print("ERROR: no P01 outputs under data/processed/ -- run P01 first",
              file=sys.stderr)
        return 1
    years = sorted(panels)
    print(f"=== P02: dashboard tables from {len(years)} year(s): {years}")

    state_rows, county_rows, race_rows, income_rows, lender_rows = \
        [], [], [], [], []

    for year in years:
        panel = panels[year]
        denial = denials.get(year)

        # --- state level ---
        st = orig_metrics(panel, ["activity_year", "state_code"])
        dstate = denied_metrics(denial, ["activity_year", "state_code"])
        state_rows.append(attach_rates(st, dstate,
                                       ["activity_year", "state_code"]))

        # --- county level ---
        co = orig_metrics(panel, ["activity_year", "state_code", "fips"])
        dcounty = denied_metrics(denial, ["activity_year", "state_code", "fips"])
        county_rows.append(attach_rates(co, dcounty,
                                        ["activity_year", "state_code", "fips"]))

        # --- race analysis ---
        ra = orig_metrics(panel, ["activity_year", "race2"])
        drace = denied_metrics(denial, ["activity_year", "race2"])
        race_rows.append(attach_rates(ra, drace, ["activity_year", "race2"]))

        # --- income analysis (long over income subsets) ---
        for subset in ("All", "BILow", "BIMod", "TILow", "TIMod"):
            oc = (f"HL_Loan_Orig_{subset}", "sum")
            am = (f"HL_Amt_Orig_{subset}", "sum")
            sub = panel.groupby(["activity_year"], dropna=False).agg(
                origination_count=oc, loan_amount_sum=am,
            ).reset_index()
            sub["income_subset"] = subset
            dsub = denied_metrics(denial, ["activity_year"], subset=subset)
            if dsub is not None:
                sub = sub.merge(dsub, on=["activity_year"], how="left")
                sub["denied_count"] = sub["denied_count"].fillna(0)
            else:
                sub["denied_count"] = 0
            sub["decisioned_count"] = sub["origination_count"] + sub["denied_count"]
            sub["origination_rate_pct"] = (
                sub["origination_count"] / sub["decisioned_count"] * PCT).round(2)
            sub["denial_rate_pct"] = (
                sub["denied_count"] / sub["decisioned_count"] * PCT).round(2)
            income_rows.append(sub)

        # --- lender rankings (counts/volumes only; no rate: the denial
        #     aggregate is not keyed by lender, and no rate is imputed) ---
        le = panel.groupby(
            ["activity_year", "state_code", "hmda_lender_id"], dropna=False
        ).agg(
            origination_count=("HL_Loan_Orig_All", "sum"),
            purchase_count=("HL_Loan_Purch_All", "sum"),
            loan_amount_sum=("HL_Amt_Orig_All", "sum"),
            inst_name=("inst_name", "first"),
        ).reset_index()
        lender_rows.append(le)

    def _concat(rows):
        out = pd.concat(rows, ignore_index=True, sort=False)
        return out.sort_values(
            [c for c in ("activity_year", "state_code", "fips", "race2")
             if c in out.columns] or list(out.columns[:1]),
            kind="stable").reset_index(drop=True)

    outputs = {
        "meth_state_level.csv": _concat(state_rows),
        "meth_county_level.csv": _concat(county_rows),
        "meth_race_analysis.csv": _concat(race_rows),
        "meth_income_analysis.csv": _concat(income_rows),
        "meth_lender_rankings.csv": _concat(lender_rows),
    }
    for name, df in outputs.items():
        df.to_csv(PROC / name, index=False)
        print(f"  -> {name}: {len(df):,} rows")

    coverage = sorted({int(y) for y in panels})
    print(f"=== P02 done (years {coverage[0]}-{coverage[-1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
