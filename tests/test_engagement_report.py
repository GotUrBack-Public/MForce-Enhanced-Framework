"""Engagement report rendering in markdown, JSON and HTML."""
import json
import unittest

from src.mforce.findings import Finding
from src.mforce.reports import engagement as report
from src.mforce.workspace.model import Engagement


def sample():
    e = Engagement(id="acme", name="Acme External", client="Acme", operator="t")
    e.scope.add("203.0.113.0/24")
    e.authorization.grant("CISO", "ROE-2026-11", "annual test")
    e.add_finding(Finding(id="F-1", title="Weak TLS", severity="high",
                          target="203.0.113.10", module="tls213",
                          recommendation="Disable TLS 1.0"))
    e.add_finding(Finding(id="F-2", title="Open redirect", severity="medium",
                          target="203.0.113.11", module="ref403"))
    e.record_run("tls213", "203.0.113.10", "allowed")
    return e


class ReportTests(unittest.TestCase):
    def test_markdown_contains_key_sections(self):
        md = report.to_markdown(sample())
        self.assertIn("# Engagement report: Acme External", md)
        self.assertIn("## Authorization", md)
        self.assertIn("Authorized by: CISO", md)
        self.assertIn("## Scope", md)
        self.assertIn("203.0.113.0/24", md)
        self.assertIn("[HIGH] Weak TLS", md)
        # most severe first
        self.assertLess(md.index("Weak TLS"), md.index("Open redirect"))

    def test_json_has_summary_and_counts(self):
        data = json.loads(report.to_json(sample()))
        self.assertEqual(data["summary"]["finding_total"], 2)
        self.assertEqual(data["summary"]["severity_counts"]["high"], 1)
        self.assertTrue(data["summary"]["authorized"])
        self.assertEqual(data["engagement"]["id"], "acme")

    def test_html_is_escaped_and_self_contained(self):
        e = sample()
        e.add_finding(Finding(id="F-3", title="<script>alert(1)</script>",
                              severity="low", target="203.0.113.12"))
        h = report.to_html(e)
        self.assertIn("<!DOCTYPE html>", h)
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertIn("&lt;script&gt;", h)

    def test_render_dispatch_and_unknown_format(self):
        self.assertTrue(report.render(sample(), "markdown"))
        with self.assertRaises(ValueError):
            report.render(sample(), "pdf")

    def test_markdown_is_deterministic(self):
        e = sample()
        self.assertEqual(report.to_markdown(e), report.to_markdown(e))

    def test_unauthorized_engagement_flagged(self):
        e = Engagement(id="x", name="X")
        e.scope.add("10.0.0.0/8")
        md = report.to_markdown(e)
        self.assertIn("Not authorized", md)


if __name__ == "__main__":
    unittest.main()
