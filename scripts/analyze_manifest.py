#!/usr/bin/env python3
"""Validate and summarize a multimodal robustness benchmark manifest."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_generator_module():
    source = ROOT / "libero" / "libero" / "benchmark" / "multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("libero_multimodal_manifest_analysis", source)
    if spec is None or spec.loader is None:
        raise ImportError(source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


generator = _load_generator_module()


def _print_group(title: str, values: dict[str, int]) -> None:
    print(f"{title}:")
    for name, count in values.items():
        print(f"  {name}: {count}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", default=str(ROOT / "benchmark_manifest.json"))
    parser.add_argument(
        "--libero-root",
        default=str(ROOT / "libero" / "libero"),
        help="Use an empty string to skip BDDL/init-state path validation",
    )
    parser.add_argument("--json", action="store_true", help="Print statistics as JSON")
    args = parser.parse_args()

    manifest = generator.load_manifest(args.manifest)
    generator.validate_manifest(manifest, libero_root=args.libero_root or None)
    stats = generator.summarize_manifest(manifest)
    if args.json:
        print(json.dumps(stats, indent=2, sort_keys=True))
        return 0

    print(f"Total tasks: {stats['total_tasks']}")
    print(f"Total variants: {stats['total_variants']}")
    _print_group("By suite", stats["by_suite"])
    _print_group("By modality", stats["by_modality"])
    _print_group("By perturbation", stats["by_perturbation"])
    _print_group("By severity", stats["by_severity"])
    _print_group("By seed index", stats["by_seed_index"])
    print("Validation: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

