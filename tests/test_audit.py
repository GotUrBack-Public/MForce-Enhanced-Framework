"""Append-only audit trail."""
import tempfile
import unittest
from pathlib import Path

from src.mforce import audit
from src.mforce.authorization import Decision


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_read_roundtrip(self):
        audit.record("workspace-new", actor="t", workspace="eng", base=self.base)
        audit.record("scope-add", actor="t", workspace="eng", target="10.0.0.0/8", base=self.base)
        entries = audit.read(self.base)
        self.assertEqual([e["action"] for e in entries], ["workspace-new", "scope-add"])
        self.assertTrue(all("at" in e for e in entries))

    def test_append_only_preserves_order(self):
        for i in range(5):
            audit.record("x", detail=str(i), base=self.base)
        entries = audit.read(self.base)
        self.assertEqual([e["detail"] for e in entries], ["0", "1", "2", "3", "4"])

    def test_record_decision_maps_allowed(self):
        allow = Decision(True, "ok", module="tcp401", target="10.0.0.1")
        deny = Decision(False, "nope", module="tcp401", target="8.8.8.8")
        audit.record_decision(allow, actor="t", workspace="eng", base=self.base)
        audit.record_decision(deny, actor="t", workspace="eng", base=self.base)
        entries = audit.read(self.base)
        self.assertEqual(entries[0]["decision"], "allowed")
        self.assertEqual(entries[1]["decision"], "refused")
        self.assertEqual(entries[0]["module"], "tcp401")

    def test_read_absent_trail_is_empty(self):
        self.assertEqual(audit.read(self.base), [])

    def test_corrupt_line_raises(self):
        path = self.base / "audit.log.jsonl"
        path.write_text('{"ok":1}\nnot json\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            audit.read(self.base)


if __name__ == "__main__":
    unittest.main()
