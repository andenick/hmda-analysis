# D04: CFPB HMDA Sources & Licenses — Data Provenance Record

## What this covers

The upstream public sources consumed by this package, their terms, and their
stable URLs.

## Sources

### 1. CFPB / FFIEC HMDA Data Browser (aggregation API + CSV export)

- **Aggregations** (state/race/ethnicity series, D01):
  `https://ffiec.cfpb.gov/v2/data-browser-api/view/aggregations`
  - query parameters: `years`, `states`, `races`, `ethnicities`,
    `actions_taken`; JSON response with `count` and `sum` per facet.
- **Loan-level CSV export** (LAR pipeline, D02):
  `https://ffiec.cfpb.gov/v2/data-browser-api/view/csv?years=<YYYY>&states=<XX>`
  - one file per state-year; gzip CSV; requires exactly one of
    states/msamds/counties/leis.
- **UI / terms**: https://ffiec.cfpb.gov/data-browser/
- **Publication pages** (bulk files, panels, documentation):
  https://ffiec.cfpb.gov/data-publication/
  - dynamic national loan-level dataset (per-year LAR/panel/TS files)
  - Reporter Panel (`{year}_public_panel_csv.*`) — optional input for
    institution attributes (respondent name, assets, other_lender_code)

### 2. Reporter Panel (optional)

- Same publication pages as above; the API does not serve it. Users who want
  full bank-filter fidelity download it per year and place it under
  `data/raw/panel/{year}_public_panel_csv.csv`.

## License / terms

- HMDA data are **U.S. Government public data** collected under the Home
  Mortgage Disclosure Act (12 U.S.C. § 2801 et seq.) and published by the
  CFPB/FFIEC for public use. No registration or API key is required.
- The HMDA dataset contains **no personally identifiable information** (it is
  a public, disclosure-protected release).
- This package's code is MIT-licensed (repo root `LICENSE`); the data remain
  under the publisher's public-use terms.

## Retrieval notes

- No API keys anywhere in this package. Both endpoints are public.
- The API is served from cache (`servedFrom: cache` field) and is
  rate-limited on heavy queries; all loaders retry with linear backoff and
  are resumable (L03 at year granularity; L04 at file granularity).
- Coverage: the aggregation API serves **2018–2024** at package time (2025
  expected ≈9 months after year end). The CSV export serves the same modern
  schema window. Pre-2018 HMDA uses the legacy FFIEC flat-file archive
  (different schema) and is out of scope here.

## Validation

V01's coverage checks encode the API-served window (2018–2024) and the
methodology window (2019–2023) so a source-side coverage change fails loudly
rather than degrading silently.
