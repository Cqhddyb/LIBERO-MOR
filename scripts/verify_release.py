#!/usr/bin/env python3
"""Verify the source snapshot and frozen manifest without loading a simulator."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_SHA256 = "2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89"


def main() -> int:
    inventory = json.loads((ROOT / "release_checksums.json").read_text())
    failed = []
    for relative, record in inventory["files"].items():
        path = ROOT / relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            failed.append(relative)
    if failed:
        raise SystemExit("Snapshot verification failed: " + ", ".join(failed))
    if hashlib.sha256((ROOT / "benchmark_manifest.json").read_bytes()).hexdigest() != MANIFEST_SHA256:
        raise SystemExit("Frozen manifest digest mismatch")
    print(f"Verified {len(inventory['files'])} payload files; frozen manifest unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
