# Reproducing the HMDA Analysis data

## Prerequisites
- Python 3.10+
- `pip install -r ../requirements.txt`

## Execution order

| Step | Script | Produces |
|---|---|---|
| 1 | `L01_fetch_state_aggregates.py` | `data/raw/state_level_allyears.csv` |
| 2 | `L02_fetch_race_aggregates.py` | `data/raw/race_allyears.csv` |
| 3 | `L03_fetch_ethnicity_aggregates.py` | `data/raw/ethnicity_allyears.csv` (resumable) |
| 4 | `L04_fetch_lar_csvs.py` | `data/raw/lar/{year}_{state}_lar.csv` (resumable, ~60+ GB full) |
| 5 | `P01_construct_lar_panel.py` | `data/processed/{year}_hmda_final_aggregated.csv` + `{year}_denial_aggregates.csv` + run manifest |
| 6 | `P02_build_dashboard_tables.py` | `data/processed/meth_*.csv` |
| 7 | `P03_harmonise.py` | `data/final/*` + data dictionary + coverage + SHA256SUMS |
| 8 | `V01_validate.py [--strict]` | exit 0 = contract satisfied |

Steps 1–3 run in minutes and are key-free. Step 4 accepts `--states/--years`
filters; run one state-year first as a smoke test. All network loaders retry
with backoff and are resumable.

## What you get

`data/final/` contains one CSV per series in `series_registry.json` (9
series), matching the registry contract, plus `data_dictionary.csv`,
`coverage.json` (actual coverage of your run), and `SHA256SUMS.txt`.

## API keys

**None required.** Both endpoints (aggregation API, CSV export) are public
CFPB services. See `../dpr/D04_cfpb_hmda_sources_dpr.md` for terms.

## Optional: Reporter Panel

For full bank-filter fidelity in P01, download `{year}_public_panel_csv.*`
per year from https://ffiec.cfpb.gov/data-publication/ into
`data/raw/panel/`. Without it, P01 runs and records which filters were
skipped in `data/processed/p01_run_manifest.json`.
