# D01: CFPB API Aggregates (state / race / ethnicity) — Data Provenance Record

## What this covers

The three API-path series (`HMDA_STATE_ORIGINATIONS`, `HMDA_RACE_ORIGINATIONS`,
`HMDA_ETHNICITY_ORIGINATIONS`): state-level and national-demographic aggregates
of HMDA mortgage originations for activity years 2018–2024, pulled directly
from the CFPB's own aggregation endpoint.

## Source

- **Name**: CFPB / FFIEC HMDA Data Browser — aggregation API
- **URL**: `https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations`
  (interactive UI: https://ffiec.cfpb.gov/data-browser/)
- **License**: U.S. Government public data (CFPB/FFIEC); public use
- **Retrieved**: 2026-08-22 (per-run; loaders log the fetch date in console output)
- **Format**: JSON over HTTPS, no API key required

## Construction method

1. **State series** — one request per `(year, state)` with
   `actions_taken=1`: 52 states × 7 years = 364 small requests. `count` and
   `sum` are written verbatim as `application_count` / `loan_amount_sum`.
2. **Race / ethnicity series** — the API requires a geography filter, but one
   request with **all states listed** returns one row per facet value: a true
   national total per category per year (nothing hand-summed).
3. `application_count` = records with `actions_taken = 1` (**loan originated**)
   — the same directly-aggregated quantity the deployed dashboard reports.
   `loan_amount_sum` = the API `sum` of `loan_amount`, nominal dollars.

## Transformations applied

- None for state/ethnicity; `race` → `derived_race` rename in the final
  output (site drop-in compatibility only — values untouched).
- Missing (year, category) results are **absent rows**, never zeros.

## Known issues

- **2019 ethnicity gap**: in the reference build the CFPB API persistently
  503'd the 2019 all-states ethnicity query (8 retries exhausted). L03 is
  resumable; re-run it to backfill if the API recovers. Declared in the
  registry; V01 tolerates the gap explicitly.
- 2025 data not yet published by CFPB at package time (≈9-month lag) —
  correctly absent.
- Pre-2018 data is not served by this API (legacy FFIEC archive, different
  schema) — out of scope for this package.

## Validation

V01 checks: file presence, required columns, no nulls in required columns,
non-negative counts/amounts, years within declared 2018–2024 coverage, and
(`--strict`) full 7-year coverage modulo the declared 2019 ethnicity gap.
