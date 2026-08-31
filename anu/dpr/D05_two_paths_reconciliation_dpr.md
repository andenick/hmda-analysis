# D05: Two Paths, Two Populations (Reconciliation Record)

## What this covers

Why the API-path series (D01) and the R-methodology series (D02) report
different numbers for the same year — and why that is by design, not a bug.

## The measured discrepancy (reference build)

| Quantity (2019) | API path (CFPB totals) | R-methodology path |
|---|---|---|
| CA originations  | 1,147,003 / $554.34bn | 326,685 / $278.17bn |
| National (race table) | 9,334,723 | 3,198,899 |

The R-methodology path is ~3× smaller. Every gap traces to a documented
filter:

1. `action_taken ∈ {1, 6}` — the R set keeps originations + purchases but
   the counts are then restricted further; the API path counts all
   originations (action 1) across **all** purposes and territories.
2. `loan_purpose ≠ 4` — "other" purposes excluded.
3. Territories (`PR`, `VI`, `AS`; county ≥ 57000) excluded from the R path;
   the API state series includes PR.
4. Bank filters (`agency ∈ {1,2,3,9}`, `other_lender_code == 0`, credit
   unions excluded) — the API path has no institution filter.
5. Rows with invalid `loan_amount` dropped from the R path.

## Rule

**Never mix the two paths in one chart or one rate.** The API path answers
"how many mortgages did CFPB count" (census-style totals); the R path answers
"what happened inside the original study's filtered population" (methodology
series). Ratios across the two populations are meaningless.

The deployed dashboard carries the same warning as a visible notice on every
methodology-backed panel; this package encodes it here as the durable
provenance record.

## Validation

V01 does not attempt to reconcile the two paths (there is no valid identity
to assert). Registry `quality.notes` carry the discrepancy reference; the
`application_count` (API path) and `origination_count` (methodology path)
column names are deliberately different so the two populations cannot be
silently joined in downstream code.
