"""Live tests of the Local dashboard HTTP API on 127.0.0.1."""
import os
import stat
import tempfile
import unittest
from pathlib import Path

import dashboard_support as support

REASON = support.skip_reason()


@unittest.skipIf(REASON, REASON or '')
class DashboardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._home = tempfile.TemporaryDirectory()
        cls.home = Path(cls._home.name)
        cls._server = support.dashboard(cls.home)
        cls.client = cls._server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._server.__exit__(None, None, None)
        cls._home.cleanup()

    def test_initial_state_lists_checks_and_limit(self):
        state = self.client.state()
        self.assertEqual(state['limit'], 100)
        self.assertEqual(state['port'], self.client.port)
        self.assertEqual([name for name, _ in state['checks']],
                         ['Dateiintegrität', 'Paketversionen', 'Zugriffsrechte', 'Datenbank'])

    def test_wrong_or_missing_key_is_rejected(self):
        self.assertEqual(self.client.request(Authorization='wrong').status, 403)
        self.assertEqual(self.client.request(Authorization='Bearer ' + 'x' * 43).status, 403)
        self.assertEqual(support.loopback_request(self.client.port, '/state').status, 403)

    def test_foreign_origin_and_host_are_rejected(self):
        self.assertEqual(self.client.request(Origin='https://example.org').status, 403)
        self.assertEqual(self.client.request(Origin='http://localhost:' + str(self.client.port)).status, 403)
        self.assertEqual(self.client.request(Host='example.org').status, 403)
        self.assertEqual(self.client.request('/', Host='localhost').status, 403)

    def test_same_origin_requests_are_accepted(self):
        response = self.client.request(Origin='http://' + self.client.host)
        self.assertEqual(response.status, 200)

    def test_static_assets_need_no_key_but_send_security_headers(self):
        for path, kind in (('/', 'text/html'), ('/app.js', 'text/javascript')):
            with self.subTest(path=path):
                response = support.loopback_request(self.client.port, path)
                self.assertEqual(response.status, 200)
                self.assertTrue(response.headers['content-type'].startswith(kind))
                self.assertEqual(response.headers['cache-control'], 'no-store')
                self.assertEqual(response.headers['referrer-policy'], 'no-referrer')
                self.assertEqual(response.headers['x-content-type-options'], 'nosniff')
                self.assertIn("default-src 'none'", response.headers['content-security-policy'])
                self.assertIn("frame-ancestors 'none'", response.headers['content-security-policy'])
                self.assertNotIn('server', response.headers)
        self.assertIn(b'getElementById', support.loopback_request(self.client.port, '/app.js').body)

    def test_rejected_responses_also_carry_security_headers(self):
        response = self.client.request(Authorization='wrong')
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertIn('content-security-policy', response.headers)

    def test_invalid_check_selection_is_rejected(self):
        for checks in ('', '4', '11', '01234', 'a', '0,1'):
            with self.subTest(checks=checks):
                self.assertEqual(self.client.audit(checks).status, 400)

    def test_audit_requires_post(self):
        self.assertEqual(self.client.request('/audit?checks=0', method='GET').status, 405)

    def test_unknown_paths_are_not_served(self):
        self.assertEqual(self.client.request('/manifest.json').status, 404)
        self.assertEqual(support.loopback_request(self.client.port, '/start.py').status, 403)

    def test_full_audit_streams_events_and_saves_report(self):
        response = self.client.audit('0123')
        self.assertEqual(response.status, 200)
        self.assertTrue(response.headers['content-type'].startswith('application/x-ndjson'))
        events = response.lines()
        self.assertEqual([e['action'] for e in events], ['begin', 'checked'] * 4 + ['saved'])
        report = events[-1]['report']
        self.assertEqual(len(report['results']), 4)
        for result in report['results']:
            with self.subTest(check=result['name']):
                self.assertTrue(result['ok'], result['detail'])
        self.assertGreaterEqual(report['ms'], 0)
        saved = self.client.state()['reports']
        self.assertEqual(saved[0]['id'], report['id'])

    def test_storage_is_private(self):
        folder = self.home / '.mforce-local'
        database = folder / 'reports.sqlite3'
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(database.stat().st_mode), 0o600)
        self.assertEqual(database.stat().st_uid, os.getuid())


@unittest.skipIf(REASON, REASON or '')
class DashboardRetentionTests(unittest.TestCase):
    def test_keeps_last_hundred_reports_across_restarts(self):
        with tempfile.TemporaryDirectory() as home:
            with support.dashboard(home) as client:
                self.assertEqual(client.state()['reports'], [])
                for _ in range(101):
                    self.assertEqual(client.audit('2').lines()[-1]['action'], 'saved')
            with support.dashboard(home) as client:
                reports = client.state()['reports']
                self.assertEqual(len(reports), 100)
                self.assertEqual(reports[0]['id'], 101)
                self.assertEqual(reports[-1]['id'], 2)

    def test_refuses_shared_report_folder(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / '.mforce-local'
            folder.mkdir(mode=0o700)
            folder.chmod(0o755)
            with self.assertRaises(AssertionError):
                with support.dashboard(home):
                    pass

    def test_reports_permission_drift_in_audit(self):
        with tempfile.TemporaryDirectory() as home:
            with support.dashboard(home) as client:
                database = Path(home) / '.mforce-local' / 'reports.sqlite3'
                database.chmod(0o644)
                events = client.audit('2').lines()
                self.assertEqual([e['action'] for e in events], ['begin', 'checked', 'error'])
                self.assertFalse(events[1]['result']['ok'])
                self.assertIn('Speichern fehlgeschlagen', events[2]['message'])
                self.assertEqual(client.request().status, 500)
                database.chmod(0o600)
                self.assertEqual(client.request().status, 200)


if __name__ == '__main__':
    unittest.main()
