"""Reproduce the county join and loan size bugs with generated inputs."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
import pandas as pd
import yaml


def load(name):
    path = Path(__file__).resolve().parents[1] / "src" / "hmda" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CountyAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "system.yml"
        self.config.write_text(yaml.safe_dump({
            "raw_paths": {"hmda_src": tmp.name}, "outputs": {"data_dir": tmp.name}}))
        self.segment = load("segment")
        self.enrich = load("enrich")
        self.loan = dict(activity_year="2021", lei="fixture", state_code="AL",
                         county_code="01001", loan_purpose="1", loan_amount="150000",
                         action_taken="1", income="30", derived_race="White",
                         ffiec_msa_md_median_family_income="100000",
                         tract_to_msa_income_percentage="35", interest_rate="4",
                         debt_to_income_ratio="35", combined_loan_to_value_ratio="83",
                         property_value="180000", derived_sex="Female", applicant_age="35")
        panel = pd.DataFrame([dict(activity_year="2021", lei="fixture",
                                   respondent_name="Test Bank", other_lender_code="0",
                                   agency_code="1", respondent_rssd="10", assets="100")])
        panel.to_csv(self.root / "2021_public_panel_csv.csv", index=False)
        (self.root / "census").mkdir()
        self.tract = dict(Year=2021, State="01", County="001", MSA_MD="12345", tract=100)

    def build(self, *changes):
        pd.DataFrame([{**self.loan, **c} for c in changes]).to_csv(
            self.root / "2021_public_lar_csv.csv", index=False)
        path = self.segment.segment_hmda(2021, self.config)
        return pd.read_parquet(path)

    def join(self, *changes, limit=None):
        pd.DataFrame([{**self.tract, **c} for c in changes]).to_parquet(
            self.root / "census" / "census_data_2021.parquet")
        path = self.enrich.enrich_segments_with_census(2021, self.config, limit=limit)
        return pd.read_parquet(path)

    def test_amount_and_full_county(self):
        df = self.build({})
        self.assertEqual(df.county_fips.iloc[0], "01001")
        self.assertEqual(df.loan_size_bucket.iloc[0], "100-250k")
        self.assertEqual(df.orig_amount_total.sum(), 150000)

    def test_legacy_and_mismatched_counties(self):
        df = self.build({"county_code": "001"}, {"county_code": "02001"})
        self.assertEqual(df.county_fips.dropna().tolist(), ["01001"])
        self.assertEqual(len(df), 2)

    def test_no_fanout_across_tracts_or_years(self):
        self.build({})
        out = self.join({}, {"tract": 200}, {"Year": 2022, "MSA_MD": "55555"})
        self.assertEqual(len(out), 1)
        self.assertEqual(out.census_msa_md.iloc[0], "12345")
        self.assertEqual(out.orig_amount_total.sum(), 150000)
        self.assertEqual(len(self.join({}, limit=0)), 0)

    def test_refuse_bad_reference(self):
        self.build({})
        for values in [[{"Year": 2020}], [{}, {"MSA_MD": "55555"}], [{"County": "bad"}]]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.join(*values)


if __name__ == "__main__":
    unittest.main()
