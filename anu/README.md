# Anu Replication Package — HMDA Analysis

Self-contained replication package for the HMDA Analysis data pipeline: how
public CFPB HMDA data becomes the dashboard's aggregates. Public internet +
Python reproduces everything. **No API keys. No data shipped** — HMDA data
are public; the scripts fetch them.

## What is replicated

The package contains **two construction paths** that intentionally do NOT
reconcile (see `dpr/D05_two_paths_reconciliation_dpr.md`):

| Path | Series | Source | Time to reproduce |
|---|---|---|---|
| **A — CFPB API aggregates** | state / race / ethnicity originations, 2018–2024 | CFPB Data Browser aggregation API | minutes |
| **B — LAR R-methodology** | lender panel + state/county/race/income/lender tables with decisioned-set denial rates, 2019–2023 | loan-level LAR CSV export (~60+ GB full national) | hours + disk |

## Quick start (Path A — minutes, key-free)

```bash
pip install -r requirements.txt
python scripts/L01_fetch_state_aggregates.py
python scripts/L02_fetch_race_aggregates.py
python scripts/L03_fetch_ethnicity_aggregates.py
python scripts/P03_harmonise.py
python scripts/V01_validate.py            # partial-tolerant
python scripts/V01_validate.py --strict   # requires full API coverage
```

## Full pipeline (Path A + B)

```bash
# smoke run first (one state-year, ~minutes):
python scripts/L04_fetch_lar_csvs.py --states AK --years 2019
python scripts/P01_construct_lar_panel.py
python scripts/P02_build_dashboard_tables.py
python scripts/P03_harmonise.py
python scripts/V01_validate.py            # validates what ran; --strict = full run

# full national (60+ GB, resumable):
python scripts/L04_fetch_lar_csvs.py
python scripts/P01_construct_lar_panel.py
python scripts/P02_build_dashboard_tables.py
python scripts/P03_harmonise.py
python scripts/V01_validate.py --strict
```

`make api`, `make lar`, `make all`, `make validate` wrap the same steps.

## Layout

```
anu/
  series_registry.json    canonical contract: 9 series, sources, units, coverage
  scripts/                L## loaders -> P## processors -> V01 validator
  dpr/                    D01–D05 data provenance records
  data/                   gitignored; raw/ processed/ final/ (produced by scripts)
```

## Outputs (data/final/)

`state_level_allyears.csv`, `race_allyears.csv` (derived_race),
`ethnicity_allyears.csv` (2019 may be absent — honest gap), `meth_lar_panel.csv`
(HL_* methodology panel), `meth_state_level.csv`, `meth_county_level.csv`,
`meth_race_analysis.csv`, `meth_income_analysis.csv`,
`meth_lender_rankings.csv` — plus `data_dictionary.csv`, `coverage.json`,
`SHA256SUMS.txt`.

## Honesty rules encoded here

- No fabricated, imputed, or estimated values anywhere; gaps are absent rows.
- Rate columns are decisioned-set rates with visible denominators
  (`dpr/D03_denial_rate_definition_dpr.md`).
- The methodology population differs from CFPB totals by design
  (`dpr/D05_two_paths_reconciliation_dpr.md`).
- Without the optional Reporter Panel, panel-dependent bank filters are
  skipped **loudly** and recorded in the run manifest — never silently.
