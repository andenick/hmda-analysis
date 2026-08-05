# Technical Directory

Analysis code for the HMDA / FFIEC Census work. This is a **code-only** release: no data
directories are shipped. See the project [README](../README.md) for setup, `DATA_ROOT` /
`OUTPUT_ROOT`, and how to run things, and [`../data/MANIFEST.md`](../data/MANIFEST.md) for
where to download the public inputs.

## What is here

Everything below exists in this repository. Nothing else in this directory tree is shipped.

### `src/` — the analysis library

| Package | Contents |
|---------|----------|
| `hmda/` | HMDA LAR loaders, enrichment, metrics, segmentation, and the direct R-methodology replication (`replicate_r.py`) |
| `census/` | FFIEC Census fixed-width flat-file parsers |
| `banks/` | Bank-level and systemic-bank metrics |
| `analysis/` | Disparity, geographic-aggregation, longitudinal, multi-scope and lender-behaviour analyses |
| `advanced_analysis/` | Report generation (PDF / LaTeX / executive summary) and stakeholder analytics |
| `economic_analysis/` | Methodology modules: comparative, multidimensional, temporal-extension, robustness testing |
| `bhutta_replication/` | Python port of the Bhutta (2011) R replication, plus diagnostics and `r_modified/` (production script + R reference `.Rmd`) |
| `validation/` | Tract-boundary correction and validation |
| `quality/` | Data-quality monitors and sample-quality assessment |
| `historical/` | Multi-vintage historical HMDA integration |
| `api/` | Dashboards — `hmda_dashboard.py` (Streamlit, maintained) and `stakeholder_dashboard.py` (Flask, served by the Docker image) with their Jinja templates |
| `r_fixes/` | R patch for the Bhutta specification |

### `scripts/` — CLI entry points

Thin command-line wrappers over the library: `hmda_cli.py`, `hmda_enrich_cli.py`,
`hmda_metrics_cli.py`, `hmda_segment_cli.py`, `census_parse_cli.py`,
`replicate_r_cli.py`, `analyze_systemic_banks.py`, `validate_replication.py`,
`create_excel_outputs.py`, `convert_csv_to_excel.py`.

## Imports

Run library modules with `Technical/` on the import path so that `src.*` resolves — for
example:

```bash
cd Technical && python src/validation/tract_boundary_corrector.py
```

## Data and outputs

No data ships with this repository. Inputs are read from `DATA_ROOT` and outputs are
written to `OUTPUT_ROOT`; both are environment variables (see the project README). Some
modules generate helper files at run time (for example
`src/validation/boundary_correction_framework.py`) — those are intentionally untracked.
