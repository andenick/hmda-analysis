# D02: LAR R-Methodology Pipeline — Data Provenance Record

## What this covers

The loan-level series (`HMDA_LAR_LENDER_PANEL` and the five `HMDA_METH_*`
dashboard tables derived from it): the project's faithful Python replication
of the original R methodology over the raw HMDA Loan/Application Register,
activity years 2019–2023.

## Source

- **Name**: CFPB HMDA Loan/Application Register (public national loan-level
  dataset), retrieved per state-year via the data-browser CSV export endpoint
- **URL**: `https://ffiec.cfpb.gov/v2/data-browser-api/view/csv?years=<YYYY>&states=<XX>`
  (one file per state-year; publication pages: https://ffiec.cfpb.gov/data-publication/)
- **License**: U.S. Government public data (CFPB/FFIEC); public use
- **Retrieved**: at run time by L04 (files carry fetch date in the run manifest)
- **Format**: gzip CSV over HTTPS, ~60+ GB total for 2019–2023
- **Optional auxiliary**: CFPB Reporter Panel (`{year}_public_panel_csv.*`,
  from https://ffiec.cfpb.gov/data-publication/), manually placed under
  `data/raw/panel/`. Supplies institution attributes: `respondent_name`,
  `assets`, `other_lender_code`, `respondent_rssd`.

## Construction method (exact R methodology)

1. **Chunked read** (50,000 rows) of each state-year LAR CSV, all fields as
   strings; optional panel merge on `(lei, activity_year)`.
2. **Filters**: `action_taken ∈ {1, 6}` (origination, purchased loan);
   `loan_purpose ≠ 4`; `state_code ∉ {PR, VI, AS}`; `county_code < 57000`;
   drop rows with invalid `loan_amount`. Rows with a **missing `county_code`**
   are dropped from the geography-keyed outputs (dropped counts recorded in
   the run manifest); the reference workspace build retained them as `00nan`
   FIPS values -- an artifact this package deliberately does not replicate.
3. **Derived columns** (R formulas):
   - `BILow`: applicant income < 50% of MSA/MD median family income
     (`income < 0.5 × ffiec_msa_md_median_family_income / 1000`)
   - `BIMod`: 50% ≤ income < 80% of MSA/MD median
   - `TILow` / `TIMod`: same bands on `tract_to_msa_income_percentage`
   - `race2`: `derived_race` recoded to White | Asian | Black | Indigenous |
     Other | NotAvail (NHPI and AIAN → Indigenous; Joint and 2+ minority →
     Other; Race/Free-Form unavailable → NotAvail)
   - `is_orig` (`action_taken == 1`), `is_purch` (`action_taken == 6`)
4. **Final aggregation**: group by `(activity_year, county_code, lei, race2,
   state_code, agency_code, respondent_rssd, respondent_name, assets,
   other_lender_code)`; for each income subset in
   `{All, BILow, BIMod, TILow, TIMod}` compute `HL_Loan_Orig_<S>`,
   `HL_Loan_Purch_<S>`, `HL_Amt_Orig_<S>`; outer-merge the subsets; fill
   metric NaNs with 0 (R multiple left_join behavior).
5. **Bank filters**: `agency_code ∈ {1,2,3,9}`; `other_lender_code == 0`;
   exclude institutions with "credit union" in the name (agency 9).
6. **Cleanup**: rename `respondent_rssd→id_rssd`, `lei→hmda_lender_id`,
   `respondent_name→inst_name`, `county_code→fips`; zero-pad FIPS to 5;
   drop rows missing FIPS or lender id.
7. **Denial pass** (this package's addition): identical geography/purpose/
   loan-amount and bank filters, but `action_taken == 3`, aggregated
   long-form by `(activity_year, state_code, fips, race2, income_subset)`
   → `{year}_denial_aggregates.csv`, consumed by P02 for decisioned-set rates.

## Transformations applied

Listed in step order above. No interpolation, estimation, or imputation at
any step; every output value is a sum of filtered source records.

## Known issues

- **Panel optionality**: without the Reporter Panel the respondent columns
  are empty and the panel-dependent bank filters (`other_lender_code`,
  credit-union exclusion, and `agency_code` **when the LAR variant does not
  carry it**) are **skipped with a loud warning** and recorded in
  `p01_run_manifest.json` — never silently. The data-browser CSV export omits
  `agency_code`; the national flat files and the Reporter Panel carry it.
- The R filters deliberately restrict the population (originations +
  purchases only, no territories, no "other" purposes), so these series are
  **not comparable** with the CFPB API totals in D01 — see D05.
- LAR vintage revisions: HMDA LAR files are periodically re-published;
  re-running the pipeline re-fetches the current vintage. Loan-level HMDA
  data is not real-time-revised; vintages are stable in practice.

## Validation

V01 checks: required HL_* columns present, no nulls in keys, non-negative
counts/amounts, FIPS zero-padded 5, rates within [0,100], actual coverage ⊆
declared 2019–2023 (`--strict` requires full coverage).
