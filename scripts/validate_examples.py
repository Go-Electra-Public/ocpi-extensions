#!/usr/bin/env python3
"""Validate every example payload against its extension JSON Schema.

Examples are non-normative, but a broken example is worse than no example, so CI
checks them. The schema is picked by extension and filename prefix (see MAPPINGS).
Examples that are OCPI response envelopes have their `data` validated; examples
that are plain OCPI objects are validated as-is.

Usage: python3 scripts/validate_examples.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
EXTENSIONS = ROOT / "extensions"


def registry_for(schema_dir: Path) -> Registry:
    """Resolve `$ref`s like "tariff.schema.json" against sibling files on disk."""
    registry = Registry()
    for path in sorted(schema_dir.glob("*.schema.json")):
        schema = json.loads(path.read_text())
        resource = Resource.from_contents(schema)
        registry = registry.with_resource(uri=path.name, resource=resource)
        if "$id" in schema:
            registry = registry.with_resource(uri=schema["$id"], resource=resource)
    return registry


# Per extension: filename prefix -> (schema file, whether the example is a full
# OCPI response envelope whose `data` is validated). Longest prefix wins.
MAPPINGS = {
    "end-user-pricing": {
        "tariffs-": ("end-user-tariffs.schema.json", True),
        "session-cost-": ("end-user-session-cost.schema.json", True),
    },
    "congestion-fee": {
        "tariff-": ("tariff.schema.json", False),
        "session-": ("session.schema.json", False),
        "cdr-": ("cdr.schema.json", False),
    },
}


def schema_for(example: Path, extension: str) -> tuple[str, bool] | None:
    mapping = MAPPINGS.get(extension, {})
    for prefix in sorted(mapping, key=len, reverse=True):
        if example.name.startswith(prefix):
            return mapping[prefix]
    return None


def validate(example: Path, schema_dir: Path, extension: str) -> list[str]:
    mapped = schema_for(example, extension)
    if mapped is None:
        return [f"no schema mapping for {example.name}"]
    schema_name, enveloped = mapped

    schema_path = schema_dir / schema_name
    payload = json.loads(example.read_text())
    registry = registry_for(schema_dir)
    validator = Draft202012Validator(
        json.loads(schema_path.read_text()), registry=registry
    )

    target = payload["data"] if enveloped else payload

    return [
        f"{'/'.join(str(p) for p in error.absolute_path) or '<root>'}: {error.message}"
        for error in validator.iter_errors(target)
    ]


def main() -> int:
    failures = 0
    checked = 0

    for examples_dir in sorted(EXTENSIONS.glob("*/examples/*")):
        version = examples_dir.name
        schema_dir = examples_dir.parent.parent / "schemas" / version
        if not schema_dir.is_dir():
            print(f"FAIL {examples_dir}: no schemas/{version} directory")
            failures += 1
            continue

        for example in sorted(examples_dir.glob("*.json")):
            checked += 1
            errors = validate(example, schema_dir, examples_dir.parent.parent.name)
            rel = example.relative_to(ROOT)
            if errors:
                failures += 1
                print(f"FAIL {rel}")
                for error in errors:
                    print(f"  {error}")
            else:
                print(f"ok   {rel}")

    print(f"\n{checked} example(s) checked, {failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
