import unittest
from datetime import datetime, timedelta, timezone
from qsignals.email_budget import MONTHLY_CAP, reserve


class EmailBudgetTest(unittest.TestCase):
    def test_same_day_and_same_deployment_do_not_send_twice(self):
        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        state, reason = reserve({}, now, 'mpri:1', 1)
        self.assertEqual(reason, 'reserved')
        self.assertEqual(reserve(state, now, 'mpri:2', 1), (None, 'daily_limit'))
        self.assertEqual(reserve(state, now + timedelta(days=1), 'mpri:1', 1),
                         (None, 'deployment_already_reserved'))

    def test_monthly_limit_stops_31st_delivery(self):
        state = {}
        for day in range(1, 31):
            state, reason = reserve(state, datetime(2026, 12, day, tzinfo=timezone.utc), str(day), 1)
            self.assertEqual(reason, 'reserved')
        self.assertEqual(state['months']['2026-12']['used'], MONTHLY_CAP)
        self.assertEqual(reserve(state, datetime(2026, 12, 31, tzinfo=timezone.utc), '31', 1),
                         (None, 'monthly_limit'))

    def test_recipients_count_against_budget_not_just_messages(self):
        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        state, _ = reserve({}, now, '1', 29)
        self.assertEqual(reserve(state, now + timedelta(days=1), '2', 2), (None, 'monthly_limit'))

    def test_utc_month_reset_does_not_reset_kst_daily_limit(self):
        now = datetime(2026, 12, 31, 23, tzinfo=timezone.utc)
        state, _ = reserve({}, now, '1', 1)
        self.assertEqual(reserve(state, now + timedelta(hours=2), '2', 1), (None, 'daily_limit'))
        state, _ = reserve(state, now + timedelta(days=1), '3', 1)
        self.assertEqual(state['months']['2027-01']['used'], 1)

    def test_invalid_ledger_or_recipient_count_fails_closed(self):
        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        for state in [{'schema_version': 2}, {'schema_version': 1, 'months': {'2026-12': {'used': -1, 'reservations': []}}}]:
            with self.assertRaises(ValueError):
                reserve(state, now, '1', 1)
        with self.assertRaises(ValueError):
            reserve({}, now, '1', 0)

    def test_ledger_api_failure_never_grants_allowance(self):
        from unittest.mock import patch
        import urllib.error
        from qsignals.email_budget import reserve_on_github
        failure = urllib.error.HTTPError('https://api.github.com', 503, 'unavailable', {}, None)
        with patch('qsignals.email_budget.request_json', side_effect=failure):
            with self.assertRaises(urllib.error.HTTPError):
                reserve_on_github('owner/repo', 'placeholder', 'mpri:1', 1)

    def test_allowance_is_granted_only_after_ledger_is_saved(self):
        from unittest.mock import patch
        import base64
        import json
        import urllib.error
        from qsignals.email_budget import reserve_on_github
        saved = []
        def api(method, url, token, body=None):
            if method == 'GET':
                raise urllib.error.HTTPError(url, 404, 'missing', {}, None)
            saved.append(json.loads(base64.b64decode(body['content'])))
            return {'content': {'sha': 'new'}}
        with patch('qsignals.email_budget.request_json', side_effect=api):
            allowed, reason = reserve_on_github('owner/repo', 'placeholder', 'mpri:1', 1)
        self.assertTrue(allowed)
        self.assertEqual(reason, 'reserved')
        self.assertEqual(sum(m['used'] for m in saved[0]['months'].values()), 1)
