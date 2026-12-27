"""Validate every PBIP/PBIR JSON file against the schema named in its $schema.

Needs internet (schemas are downloaded from Microsoft). Run: python src/validate_pbip.py
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import requests
from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "https://developer.microsoft.com/json-schemas/"
MIRROR = "https://raw.githubusercontent.com/microsoft/json-schemas/main/"


@lru_cache(maxsize=None)
def schema(url: str) -> dict:
    """Download one schema (from Microsoft's GitHub mirror)."""
    response = requests.get(url.replace(PUBLIC, MIRROR), timeout=60)
    response.raise_for_status()
    return json.loads(response.content.decode("utf-8-sig"))


def retrieve(url: str) -> Resource:
    return Resource.from_contents(schema(url), default_specification=DRAFT7)


def validate(path: Path) -> list[str]:
    """Return readable errors for one file."""
    document = json.loads(path.read_text(encoding="utf-8"))
    url = document.get("$schema")
    if not url:
        return []
    root = dict(schema(url))
    root["$id"] = url
    validator = Draft7Validator(root, registry=Registry(retrieve=retrieve))
    return [f"{path.relative_to(ROOT)}: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}"
            for e in validator.iter_errors(document)]


def main() -> int:
    files = [p for p in (ROOT / "dashboard").rglob("*")
             if p.suffix in (".json", ".pbir", ".pbism", ".pbip") and "StaticResources" not in p.parts
             and ".pbi" not in p.parts]
    errors = [e for p in files for e in validate(p)]
    print("\n".join(errors[:40]))
    print(f"{len(files)} files checked, {len(errors)} schema errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
