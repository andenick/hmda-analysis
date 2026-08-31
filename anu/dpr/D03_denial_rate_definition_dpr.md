# D03: Denial-Rate Definition (Decisioned Set) — Data Provenance Record

## What this covers

The definition, denominator, and honesty rules for every rate column this
package ships (`denial_rate_pct`, `origination_rate_pct` on the
`HMDA_METH_*` tables).

## Source

- Derived quantity: numerator and denominator are both direct aggregates of
  the filtered LAR (see D02). No external series is involved.

## Construction method

```
origination_count = Σ records with action_taken == 1   (R filters applied)
denied_count      = Σ records with action_taken == 3   (same filters)
decisioned_count  = origination_count + denied_count
denial_rate_pct      = denied_count      / decisioned_count × 100
origination_rate_pct = origination_count / decisioned_count × 100
```

The **decisioned set** is applications that received a definitive lender
decision (originated or denied). Withdrawn (4), incomplete (5), pre-approval
cases (7/8), and purchased loans (6) are excluded from the denominator *by
definition* — that is what makes the rate a decisioned-set rate.

Both numerator and denominator pass the **same** filter stack (geography,
purpose, loan-amount, agency, and — when the Reporter Panel is supplied —
`other_lender_code` and credit-union exclusion), so the ratio is apples to
apples at every level of aggregation.

## Transformations applied

- Rates rounded to 2 decimals; `decisioned_count` shipped alongside every
  rate so the denominator is always visible.

## Known issues / history

- **Why this exists**: earlier dashboard tables shipped mislabeled
  `origination_rate` / `denial_rate_mean` columns computed on inconsistent
  denominators (e.g. origination counts from the filtered panel divided by
  filtered-set sizes; a stale fork displayed an "approval rate" that was
  actually the origination share of a filtered subset). The repo's
  data-correctness pass replaced those with the decisioned-set convention
  above, and this package continues that convention with explicitly-named
  columns.
- Purchased loans (`action_taken == 6`) are counted in
  `purchase_count` but never enter a rate denominator.
- Lender-level tables ship **no rate**: the denial aggregate is not keyed by
  lender, and no rate is imputed.

## Validation

V01 asserts every `*_pct` column lies in [0, 100] and that
`decisioned_count` is present wherever a rate is present.
