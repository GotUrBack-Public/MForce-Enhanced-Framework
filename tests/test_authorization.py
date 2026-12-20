"""The authorization gate: the mandatory check before a module runs."""
import unittest

from src.mforce.authorization import evaluate
from src.mforce.workspace.model import Engagement


def manifest(**kw):
    base = dict(id="tcp401", permission="authorized-network")
    base.update(kw)
    return base


def engagement(scope=None, authorized=False):
    e = Engagement(id="eng", name="Eng")
    for entry in scope or []:
        e.scope.add(entry)
    if authorized:
        e.authorization.grant("CISO", "ROE-1")
    return e


class GateTests(unittest.TestCase):
    def test_local_module_always_allowed(self):
        d = evaluate(manifest(permission="local"), "", None)
        self.assertTrue(d.allowed)

    def test_maintenance_module_allowed(self):
        self.assertTrue(evaluate(manifest(permission="maintenance"), "", None).allowed)

    def test_network_module_needs_engagement(self):
        d = evaluate(manifest(permission="passive-network"), "example.com", None)
        self.assertFalse(d.allowed)
        self.assertIn("no active engagement", d.reason)

    def test_network_module_needs_target(self):
        d = evaluate(manifest(permission="passive-network"), "", engagement(["10.0.0.0/8"]))
        self.assertFalse(d.allowed)
        self.assertIn("target is required", d.reason)

    def test_empty_scope_refused(self):
        d = evaluate(manifest(permission="passive-network"), "10.0.0.1", engagement([]))
        self.assertFalse(d.allowed)
        self.assertIn("empty scope", d.reason)

    def test_out_of_scope_refused(self):
        d = evaluate(manifest(), "8.8.8.8", engagement(["10.0.0.0/8"], authorized=True))
        self.assertFalse(d.allowed)
        self.assertIn("outside the authorized scope", d.reason)

    def test_authorized_network_requires_signed_authorization(self):
        d = evaluate(manifest(), "10.0.0.1", engagement(["10.0.0.0/8"], authorized=False))
        self.assertFalse(d.allowed)
        self.assertIn("no signed authorization", d.reason)

    def test_authorized_network_allowed_when_signed_and_in_scope(self):
        d = evaluate(manifest(), "10.0.0.1", engagement(["10.0.0.0/8"], authorized=True))
        self.assertTrue(d.allowed)

    def test_passive_in_scope_allowed_without_signature(self):
        d = evaluate(manifest(permission="passive-network"), "10.0.0.1",
                     engagement(["10.0.0.0/8"], authorized=False))
        self.assertTrue(d.allowed)

    def test_requires_authorization_flag_forces_signature(self):
        m = manifest(permission="passive-network", requires_authorization=True)
        d = evaluate(m, "10.0.0.1", engagement(["10.0.0.0/8"], authorized=False))
        self.assertFalse(d.allowed)
        self.assertIn("no signed authorization", d.reason)

    def test_decision_is_falsey_when_denied(self):
        self.assertFalse(bool(evaluate(manifest(), "8.8.8.8", None)))


if __name__ == "__main__":
    unittest.main()
