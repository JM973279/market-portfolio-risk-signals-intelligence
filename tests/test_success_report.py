import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from qsignals.independent_checks import validate
from qsignals.success_report import ROOT, render


class SuccessReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validation = validate(ROOT)

    def report(self, validation):
        return render(ROOT, validation, site_url='https://example.com', run_url='https://github.com/example/run',
                      commit='abc123', version='12', now=datetime(2026, 12, 2, 0, tzinfo=timezone.utc))

    def test_email_contains_actual_dates_and_verification(self):
        text = self.report(self.validation)
        self.assertIn('2026-12-02 09:00 KST', text)
        self.assertIn('불일치: 0건', text)
        self.assertIn('배포 버전: 12', text)
        for folder in ['data/portfolio', 'data/portfolio-kr']:
            current = json.loads((ROOT / folder / 'current.json').read_text())
            self.assertIn(current['price_as_of'], text)
            self.assertIn(current['collection']['risk_as_of'], text)

    def test_failure_cannot_be_reported_as_success(self):
        report = copy.deepcopy(self.validation)
        report['passed'] = False
        with self.assertRaisesRegex(ValueError, 'did not all pass'):
            self.report(report)

    def test_missing_check_cannot_be_reported_as_success(self):
        report = copy.deepcopy(self.validation)
        del report['sections']['portfolios']
        with self.assertRaises(ValueError):
            self.report(report)

    def test_changed_input_cannot_be_reported_as_verified(self):
        report = copy.deepcopy(self.validation)
        report['inputs']['data/portfolio/current.json'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'no longer matches'):
            self.report(report)

    def test_path_outside_checkout_cannot_be_reported_as_verified(self):
        report = copy.deepcopy(self.validation)
        report['inputs']['../../elsewhere'] = '0' * 64
        with self.assertRaises(ValueError):
            self.report(report)
