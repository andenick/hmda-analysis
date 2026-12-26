from __future__ import annotations

import os
from typing import Optional, List

import duckdb
import yaml


def load_yaml_config(config_path: str) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def enrich_segments_with_census(year: int, config_path: str = "python_project.yaml", limit: Optional[int] = None) -> str:
    cfg = load_yaml_config(config_path)
    seg_path = os.path.join(cfg["outputs"]["data_dir"], "hmda", "segments", f"segments_{year}.parquet")
    cen_path = os.path.join(cfg["outputs"]["data_dir"], "census", f"census_data_{year}.parquet")
    if not os.path.exists(seg_path):
        raise FileNotFoundError(seg_path)
    if not os.path.exists(cen_path):
        raise FileNotFoundError(cen_path)

    if limit is not None and limit < 0:
        raise ValueError("limit must be nonnegative")
    out_dir = os.path.join(cfg["outputs"]["data_dir"], "hmda", "enriched")
    os.makedirs(out_dir, exist_ok=True)
    suffix = "" if limit is None else f"_sample_{int(limit)}"
    out_path = os.path.join(out_dir, f"segments_with_census_{year}{suffix}.parquet")

    with duckdb.connect() as con:
        census = con.from_parquet(cen_path)
        census.create_view("cen")
        con.from_parquet(seg_path).create_view("seg")
        state = next((c for c in ("FIPS State Code", "State", "state")
                      if c in census.columns), None)
        county = next((c for c in ("FIPS County Code", "County", "county")
                       if c in census.columns), None)
        if not state or not county:
            raise ValueError("Census data must have state and county columns")
        # Compare annual assignments at the grain of the segment summary.
        # Multiple tracts per county are expected. Conflicting MSAs are not
        # representable without returning to tract-level loan records.
        con.execute(f"""
            CREATE TEMP TABLE county_msa AS
            WITH src AS (
                SELECT trim(CAST("{state}" AS VARCHAR)) AS st,
                       trim(CAST("{county}" AS VARCHAR)) AS cnty,
                       MSA_MD
                FROM cen WHERE TRY_CAST(Year AS INTEGER) = ?
            ), keyed AS (
                SELECT CASE
                    WHEN regexp_full_match(st, '[0-9]{{1,2}}')
                         AND regexp_full_match(cnty, '[0-9]{{1,3}}')
                        THEN lpad(st, 2, '0') || lpad(cnty, 3, '0')
                    WHEN regexp_full_match(st, '[0-9]{{1,2}}')
                         AND regexp_full_match(cnty, '[0-9]{{5}}')
                         AND left(cnty, 2) = lpad(st, 2, '0') THEN cnty
                END AS county_fips, MSA_MD
                FROM src
            )
            SELECT DISTINCT county_fips, MSA_MD, ? AS census_year FROM keyed
        """, [int(year), int(year)])
        if not con.execute("SELECT count(*) FROM county_msa").fetchone()[0]:
            raise ValueError("No census records for the requested year")
        if con.execute("""
                SELECT 1 FROM county_msa GROUP BY county_fips
                HAVING county_fips IS NULL OR count(*) > 1 LIMIT 1
                """).fetchone():
            raise ValueError("Invalid census key or conflicting county MSAs")
        result = con.sql("""
            SELECT s.*, c.census_year, c.MSA_MD AS census_msa_md
            FROM seg s LEFT JOIN county_msa c USING(county_fips)
        """)
        if limit is not None:
            result = result.limit(int(limit))
        result.write_parquet(out_path)
    return out_path
