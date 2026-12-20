"""Built-in module permission classifications.

Labels are declared by each manifest; this policy only decides which labels
are plausible for a category, so a new module needs no code change here.
The labels stay descriptive: implementations must still enforce safety.
"""
from ..catalog.loader import PERMISSIONS

KNOWN = PERMISSIONS
# Offensive modules either work offline ("local") or touch a target, which
# always needs explicit authorization; they may never claim a lighter
# network label. Only the updater performs maintenance operations.
CATEGORY_RULES = {
    "offensive": frozenset({"local", "authorized-network"}),
    "upd": frozenset({"maintenance"}),
}
DEFAULT_RULE = frozenset({"local", "passive-network", "authorized-network"})


def allowed(category):
    """Return the permission labels accepted for a category."""
    return CATEGORY_RULES.get(category, DEFAULT_RULE)


def problem(module):
    """Return a readable reason when a manifest's permission is not acceptable."""
    label = module.get("permission")
    if label not in KNOWN:
        return f"unknown permission label {label!r}; expected one of {sorted(KNOWN)}"
    accepted = allowed(module.get("category"))
    if label not in accepted:
        return (f"permission {label!r} is not allowed for category "
                f"{module.get('category')!r}; expected one of {sorted(accepted)}")
    return None

