"""The authorization gate consulted before a module runs against a target.

This is the single decision point that turns the framework from a collection
of tools into something an organization can run under a rules-of-engagement
contract. It never relaxes a module's own safety checks; it adds a mandatory
layer in front of them:

* modules that act only on the local host (``local``) or perform maintenance
  (``maintenance``) are always allowed -- they have no external target;
* any module that reaches a network target requires an active engagement and
  the target to be inside that engagement's authorized scope;
* modules that actively probe a target (``authorized-network``, or any module
  whose manifest sets ``requires_authorization``) additionally require a
  recorded, signed authorization.

The result is a structured :class:`Decision`; callers must refuse to run when
``allowed`` is false and should surface ``reason`` to the operator.

Standard library only.
"""
from __future__ import annotations

import dataclasses

LOCAL_PERMISSIONS = frozenset({"local", "maintenance"})
NETWORK_PERMISSIONS = frozenset({"passive-network", "authorized-network"})


@dataclasses.dataclass
class Decision:
    """The outcome of an authorization check."""

    allowed: bool
    reason: str
    module: str = ""
    target: str = ""

    def __bool__(self):
        return self.allowed


def _needs_signed_authorization(manifest):
    if manifest.get("requires_authorization"):
        return True
    return manifest.get("permission") == "authorized-network"


def _needs_target(manifest):
    return manifest.get("permission") in NETWORK_PERMISSIONS


def evaluate(manifest, target, engagement):
    """Return a :class:`Decision` for running *manifest* against *target*.

    *engagement* is the active :class:`mforce.workspace.Engagement` or None.
    """
    module_id = manifest.get("id", "?")
    permission = manifest.get("permission")
    needs_signed = _needs_signed_authorization(manifest)

    if manifest.get("handoff"):
        # An operator-driven external console (for example Metasploit): there is
        # no single target for the gate to check because the operator selects
        # targets inside the tool. It still requires a signed engagement with a
        # defined scope, so the rules of engagement are on record first.
        if engagement is None:
            return Decision(False, "no active engagement; a handoff tool needs a signed, "
                            "scoped engagement first", module_id, "")
        if not engagement.scope:
            return Decision(False, f"engagement {engagement.id!r} has an empty scope; define the "
                            f"authorized targets before handing off", module_id, "")
        if not engagement.authorization.authorized:
            return Decision(False, f"engagement {engagement.id!r} has no signed authorization; "
                            f"record the rules-of-engagement approval first", module_id, "")
        return Decision(True, "handoff authorized by a signed, scoped engagement", module_id, "")

    if not _needs_target(manifest):
        if permission not in LOCAL_PERMISSIONS:
            # A non-local permission we do not recognise as network-bound: be strict.
            return Decision(False, f"unknown permission {permission!r}; refusing", module_id, target or "")
        if not needs_signed:
            return Decision(True, "local action; no external target", module_id, target or "")
        # A local action that still needs explicit sign-off (e.g. traffic capture
        # or offline credential auditing): require a signed engagement, no scope.
        if engagement is None:
            return Decision(False, "no active engagement; this local action needs a signed "
                            "authorization first", module_id, target or "")
        if not engagement.authorization.authorized:
            return Decision(False, f"engagement {engagement.id!r} has no signed authorization; "
                            f"record the rules-of-engagement approval first", module_id, target or "")
        return Decision(True, "local action authorized by signed engagement", module_id, target or "")

    if not target or not str(target).strip():
        return Decision(False, "a target is required for this module", module_id, "")
    target = str(target).strip()

    if engagement is None:
        return Decision(False, "no active engagement; select or create a workspace first",
                        module_id, target)

    if not engagement.scope:
        return Decision(False, f"engagement {engagement.id!r} has an empty scope; add the "
                        f"authorized targets first", module_id, target)

    if not engagement.scope.contains(target):
        return Decision(False, f"target {target!r} is outside the authorized scope of "
                        f"engagement {engagement.id!r}", module_id, target)

    if _needs_signed_authorization(manifest):
        auth = engagement.authorization
        if not auth.authorized:
            return Decision(False, f"engagement {engagement.id!r} has no signed authorization; "
                            f"record the rules-of-engagement approval first", module_id, target)

    return Decision(True, "authorized: target in scope"
                    + (" with signed approval" if _needs_signed_authorization(manifest) else ""),
                    module_id, target)
