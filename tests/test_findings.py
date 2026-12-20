"""Finding model: validation, severity ordering and serialization."""
import unittest

from src.mforce.findings import (
    Finding,
    FindingError,
    SEVERITIES,
    severity_counts,
    severity_rank,
    sort_by_severity,
)


class FindingModelTests(unittest.TestCase):
    def make(self, **kw):
        base = dict(id="F-1", title="Issue", severity="high", target="10.0.0.1")
        base.update(kw)
        return Finding(**base)

    def test_valid_finding_defaults_timestamp(self):
        f = self.make()
        self.assertTrue(f.created_at)
        self.assertEqual(f.status, "open")

    def test_rejects_bad_severity_status_and_id(self):
        with self.assertRaises(FindingError):
            self.make(severity="catastrophic")
        with self.assertRaises(FindingError):
            self.make(status="pending")
        with self.assertRaises(FindingError):
            self.make(id="bad id with spaces")
        with self.assertRaises(FindingError):
            self.make(title="   ")

    def test_severity_rank_orders_bands(self):
        ranks = [severity_rank(s) for s in SEVERITIES]
        self.assertEqual(ranks, sorted(ranks))
        self.assertLess(severity_rank("info"), severity_rank("critical"))

    def test_sort_puts_most_severe_first(self):
        items = [self.make(id="a", severity="low"),
                 self.make(id="b", severity="critical"),
                 self.make(id="c", severity="medium")]
        ordered = [f.id for f in sort_by_severity(items)]
        self.assertEqual(ordered, ["b", "c", "a"])

    def test_counts_cover_every_band(self):
        counts = severity_counts([self.make(id="a", severity="low"),
                                  self.make(id="b", severity="low")])
        self.assertEqual(counts["low"], 2)
        self.assertEqual(set(counts), set(SEVERITIES))

    def test_roundtrip_dict(self):
        f = self.make(description="d", recommendation="r", evidence="e", status="confirmed")
        again = Finding.from_dict(f.to_dict())
        self.assertEqual(again.to_dict(), f.to_dict())

    def test_from_dict_rejects_unknown_keys(self):
        with self.assertRaises(FindingError):
            Finding.from_dict({"id": "F-1", "title": "t", "severity": "low",
                               "target": "x", "bogus": 1})


if __name__ == "__main__":
    unittest.main()
