# Anu replication package -- HMDA Analysis
# Run from the anu/ directory.

PY ?= python

api:            ## Path A: CFPB API aggregates (minutes, key-free)
	$(PY) scripts/L01_fetch_state_aggregates.py
	$(PY) scripts/L02_fetch_race_aggregates.py
	$(PY) scripts/L03_fetch_ethnicity_aggregates.py

lar-smoke:       ## Path B smoke: one state-year (~minutes)
	$(PY) scripts/L04_fetch_lar_csvs.py --states AK --years 2019

lar:             ## Path B full: national LAR 2019-2023 (~60+ GB, resumable)
	$(PY) scripts/L04_fetch_lar_csvs.py

build:           ## P01 + P02 (whatever LAR files are on disk)
	$(PY) scripts/P01_construct_lar_panel.py
	$(PY) scripts/P02_build_dashboard_tables.py

finalise:        ## P03: harmonise into data/final/
	$(PY) scripts/P03_harmonise.py

validate:        ## V01 (partial-tolerant)
	$(PY) scripts/V01_validate.py

validate-strict: ## V01 --strict (full national run required)
	$(PY) scripts/V01_validate.py --strict

all: api build finalise validate
full: api lar build finalise validate-strict

.PHONY: api lar-smoke lar build finalise validate validate-strict all full
