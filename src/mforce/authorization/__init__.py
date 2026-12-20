"""The authorization gate for module execution."""
from .gate import Decision, evaluate, LOCAL_PERMISSIONS, NETWORK_PERMISSIONS

__all__ = ["Decision", "evaluate", "LOCAL_PERMISSIONS", "NETWORK_PERMISSIONS"]
