"""Engagement scope, model and persistent store."""
import tempfile
import unittest
from pathlib import Path

from src.mforce.findings import Finding
from src.mforce.workspace import Scope, ScopeError, WorkspaceError, store
from src.mforce.workspace.model import Authorization, Engagement, slugify


class ScopeTests(unittest.TestCase):
    def test_accepts_and_normalizes_entries(self):
        s = Scope(["10.0.0.5", "203.0.113.0/24", "App.Example.COM", "*.acme.example"])
        self.assertIn("10.0.0.5/32", s.entries)
        self.assertIn("203.0.113.0/24", s.entries)
        self.assertIn("app.example.com", s.entries)
        self.assertIn("*.acme.example", s.entries)

    def test_rejects_garbage(self):
        for bad in ["", "   ", "not a host!", "999.999.0.0/8 extra", "*.*.com"]:
            with self.assertRaises(ScopeError):
                Scope([bad])

    def test_contains_addresses_and_cidr(self):
        s = Scope(["203.0.113.0/24", "10.0.0.5"])
        self.assertTrue(s.contains("203.0.113.10"))
        self.assertFalse(s.contains("203.0.114.1"))
        self.assertTrue(s.contains("10.0.0.5"))
        self.assertFalse(s.contains("10.0.0.6"))
        self.assertFalse(s.contains("8.8.8.8"))

    def test_contains_hostnames_and_wildcard(self):
        s = Scope(["app.example.com", "*.acme.example"])
        self.assertTrue(s.contains("app.example.com"))
        self.assertTrue(s.contains("APP.EXAMPLE.COM"))
        self.assertTrue(s.contains("api.acme.example"))
        self.assertFalse(s.contains("acme.example"))  # bare apex not matched by *.
        self.assertFalse(s.contains("evil.com"))

    def test_empty_scope_is_falsey(self):
        self.assertFalse(Scope())
        self.assertTrue(Scope(["10.0.0.0/8"]))

    def test_roundtrip(self):
        s = Scope(["10.0.0.0/8", "*.x.example"])
        self.assertEqual(Scope.from_list(s.to_list()).entries, s.entries)


class AuthorizationTests(unittest.TestCase):
    def test_grant_requires_approver_and_reference(self):
        a = Authorization()
        with self.assertRaises(WorkspaceError):
            a.grant("", "ROE-1")
        with self.assertRaises(WorkspaceError):
            a.grant("CISO", "")
        a.grant("CISO", "ROE-1", "note")
        self.assertTrue(a.authorized)
        self.assertTrue(a.authorized_at)
        a.revoke()
        self.assertFalse(a.authorized)


class EngagementTests(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Acme External Q4"), "acme-external-q4")
        with self.assertRaises(WorkspaceError):
            slugify("!!!")

    def test_add_finding_rejects_duplicates(self):
        e = Engagement(id="x", name="X")
        e.add_finding(Finding(id="F-1", title="t", severity="low", target="a"))
        with self.assertRaises(WorkspaceError):
            e.add_finding(Finding(id="F-1", title="t2", severity="low", target="b"))

    def test_roundtrip_dict(self):
        e = Engagement(id="x", name="X", client="C", operator="O")
        e.scope.add("10.0.0.0/8")
        e.authorization.grant("CISO", "ROE-1")
        e.add_finding(Finding(id="F-1", title="t", severity="high", target="10.0.0.1"))
        e.add_host("10.0.0.1", "host.local")
        e.record_run("tcp401", "10.0.0.1", "allowed")
        again = Engagement.from_dict(e.to_dict())
        self.assertEqual(again.to_dict(), e.to_dict())

    def test_from_dict_rejects_unknown_keys(self):
        with self.assertRaises(WorkspaceError):
            Engagement.from_dict({"id": "x", "name": "X", "bogus": 1})


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_list_load_delete(self):
        e = store.create("Acme External", client="Acme", operator="t", base=self.base)
        self.assertEqual(store.list_ids(self.base), ["acme-external"])
        loaded = store.load("acme-external", self.base)
        self.assertEqual(loaded.name, "Acme External")
        store.delete("acme-external", self.base)
        self.assertEqual(store.list_ids(self.base), [])

    def test_create_rejects_duplicate(self):
        store.create("Dup", base=self.base)
        with self.assertRaises(WorkspaceError):
            store.create("Dup", base=self.base)

    def test_active_pointer(self):
        store.create("One", base=self.base)
        store.create("Two", base=self.base)
        self.assertIsNone(store.get_active(self.base))
        store.set_active("two", self.base)
        self.assertEqual(store.get_active(self.base), "two")
        self.assertEqual(store.load_active(self.base).id, "two")
        store.delete("two", self.base)
        self.assertIsNone(store.get_active(self.base))  # cleared on delete

    def test_load_missing_raises(self):
        with self.assertRaises(WorkspaceError):
            store.load("nope", self.base)

    def test_set_active_unknown_raises(self):
        with self.assertRaises(WorkspaceError):
            store.set_active("ghost", self.base)


if __name__ == "__main__":
    unittest.main()
