"""Inject wrong outputs to prove the independent gate rejects mathematical defects."""
import copy
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qsignals import independent_checks as checks
from qsignals import portfolio

ROOT = Path(__file__).resolve().parents[1]


class IndependentChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # Only small source/export files are copied; portfolio snapshots are read-only links.
        for folder in ['data/input', 'data/calendar', 'data/events', 'market_engine/scenarios',
                       'frontend/public/data', 'reports']:
            shutil.copytree(ROOT / folder, self.root / folder)
        for folder in ['data/portfolio', 'data/portfolio-kr']:
            (self.root / folder).symlink_to(ROOT / folder, target_is_directory=True)

    def mutate_json(self, path, mutate):
        target = self.root / path
        data = json.loads(target.read_text())
        mutate(data)
        target.write_text(json.dumps(data))

    def test_stored_inputs_pass_and_report_has_evidence(self):
        report = checks.validate(self.root, self.root / 'evidence.json')
        self.assertTrue(report['passed'])
        self.assertEqual(len(report['sections']['portfolios']['checked']), 4)
        self.assertIn('data/portfolio/current.json', report['inputs'])
        self.assertEqual(json.loads((self.root / 'evidence.json').read_text()), report)

    def test_scenario_drawdown_error_is_detected(self):
        self.mutate_json('frontend/public/data/us-scenarios.json',
                         lambda d: d['episodes'][0]['metrics'].update(max_drawdown=-0.99))
        result = checks.check_scenarios_and_preopen(self.root)
        self.assertTrue(any('price_metrics' in e['label'] for e in result['mismatches']))

    def test_dropped_scenarios_are_detected(self):
        self.mutate_json('frontend/public/data/us-scenarios.json', lambda d: d.update(episodes=[]))
        self.assertTrue(checks.check_scenarios_and_preopen(self.root)['mismatches'])

    def test_preopen_wrong_latest_date_and_missing_history_are_detected(self):
        self.mutate_json('frontend/public/data/korea-preopen.json',
                         lambda d: (d['latest'].update(usDate='2000-01-01'), d['history'].pop()))
        labels = {e['label'] for e in checks.check_scenarios_and_preopen(self.root)['mismatches']}
        self.assertIn('preopen:history_dates', labels)
        self.assertIn('preopen:latest', labels)

    def test_event_verdict_error_is_detected(self):
        target = self.root / 'reports/event_diagnostics.csv'
        target.write_text(target.read_text().replace('IN_STRESS', 'MISSED', 1))
        self.assertTrue(checks.check_scores_and_events(self.root)['mismatches'])

    def test_independent_portfolio_math_catches_production_regression(self):
        original = portfolio.analyze
        def wrong(*args, **kwargs):
            result = copy.deepcopy(original(*args, **kwargs))
            result['summary']['return'] += .1
            return result
        with patch('qsignals.portfolio.analyze', side_effect=wrong):
            result = checks.check_portfolios(self.root)
        self.assertTrue(any(e['label'].endswith(':total_return') for e in result['mismatches']))

    def test_nan_portfolio_result_fails_instead_of_passing_tolerance(self):
        original = portfolio.analyze
        def wrong(*args, **kwargs):
            result = copy.deepcopy(original(*args, **kwargs))
            result['summary']['return'] = math.nan
            return result
        with patch('qsignals.portfolio.analyze', side_effect=wrong):
            with self.assertRaises(checks.CalculationMismatch):
                checks.validate(self.root, self.root / 'evidence.json')
        evidence = json.loads((self.root / 'evidence.json').read_text())
        self.assertFalse(evidence['passed'])
        self.assertNotIn(': NaN', (self.root / 'evidence.json').read_text())

    def test_missing_source_is_failure_and_report_is_retained(self):
        (self.root / 'data/input/korea_scores.csv').unlink()
        evidence = self.root / 'evidence.json'
        with self.assertRaises(checks.CalculationMismatch):
            checks.validate(self.root, evidence)
        self.assertFalse(json.loads(evidence.read_text())['passed'])
