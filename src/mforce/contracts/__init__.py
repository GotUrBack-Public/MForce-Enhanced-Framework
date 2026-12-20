"""Contracts for independently deployable tool descriptors."""
import json
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parent


def load_schema(name="manifest"):
    """Return a bundled JSON schema as a dictionary (``<name>.schema.json``)."""
    path = SCHEMA_DIR / f"{name}.schema.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: schema must be a JSON object")
    return data
