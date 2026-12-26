"""Offline regressions for P01 and P02. Run with unittest discovery."""
import contextlib
import importlib.util
import io
from pathlib import Path
import shutil
import tempfile
import unittest

import pandas as pd


def load(source):
    spec = importlib.util.spec_from_file_location(source.stem, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LarAggregation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        scripts = self.root / 'scripts'
        scripts.mkdir()
        for src in (Path(__file__).resolve().parents[1] / 'scripts').glob('P0[12]_*.py'):
            shutil.copy(src, scripts)
        self.p1 = load(next(scripts.glob('P01_*.py')))
        self.p2 = load(next(scripts.glob('P02_*.py')))
        self.p1.CHUNK = 2
        self.row = dict(activity_year='2021', lei='fixture', state_code='AL',
                        county_code='01001', loan_purpose='1', loan_amount='150000',
                        action_taken='1', income='30', derived_race='White',
                        ffiec_msa_md_median_family_income='100000',
                        tract_to_msa_income_percentage='35')

    def build(self, *overrides):
        path = self.root / 'sample.csv'
        pd.DataFrame([{**self.row, **changes} for changes in overrides]).to_csv(path, index=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.p1.process_year(2021, [path])

    def dashboard(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.p2.main(), 0)
        return pd.read_csv(self.p2.PROC / 'meth_income_analysis.csv').set_index('income_subset')

    def test_purchases_separate_from_originated_dollars(self):
        self.build({}, dict(action_taken='6', loan_amount='85000'),
                   dict(action_taken='3', loan_amount='68000'))
        panel = pd.read_csv(self.p1.OUT / '2021_hmda_final_aggregated.csv').iloc[0]
        self.assertEqual(panel.HL_Amt_Orig_All, 235000)  # legacy total
        self.assertEqual(panel.HL_Amt_OrigOnly_All, 150000)
        self.assertEqual(panel.HL_Amt_Purch_All, 85000)
        self.assertEqual(panel.HL_Amt_OrigOnly_BIMod, 0)
        self.assertEqual(self.dashboard().loc['All', 'denial_rate_pct'], 50)

    def test_no_denials_is_measured_zero(self):
        self.build({})
        rates = self.dashboard()
        self.assertEqual(rates.loc['All', 'denial_rate_pct'], 0)
        self.assertTrue(pd.isna(rates.loc['BIMod', 'denial_rate_pct']))

    def test_denied_only_group(self):
        self.build(dict(action_taken='3'))
        rates = self.dashboard()
        self.assertEqual(rates.loc['All', 'denial_rate_pct'], 100)

    def test_missing_denial_file_is_unknown(self):
        self.build({}, dict(income='60', tract_to_msa_income_percentage='60'))
        (self.p1.OUT / '2021_denial_aggregates.csv').unlink()
        rates = self.dashboard()
        self.assertTrue(rates.denied_count.isna().all())
        self.assertTrue(rates.denial_rate_pct.isna().all())

    def test_reject_duplicate_panel_keys(self):
        self.p1.RAW_PANEL.mkdir(parents=True)
        reporter = dict(activity_year='2021', lei='fixture', respondent_name='Test Bank',
                        other_lender_code='0', agency_code='1', respondent_rssd='10', assets='100')
        pd.DataFrame([reporter] * 2).to_csv(self.p1.RAW_PANEL / '2021_public_panel_csv.csv',
                                          index=False)
        with self.assertRaises(pd.errors.MergeError):
            self.build({})


if __name__ == '__main__':
    unittest.main()
