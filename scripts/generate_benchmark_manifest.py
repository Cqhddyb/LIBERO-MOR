#!/usr/bin/env python3
"""Generate a deterministic multimodal LIBERO evaluation specification.

This command only writes JSON metadata.  It never creates an environment,
runs a VLA, performs a rollout, or trains a model.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_generator_module():
    source = ROOT / "libero" / "libero" / "benchmark" / "multimodal_manifest.py"
    spec = importlib.util.spec_from_file_location("libero_multimodal_manifest", source)
    if spec is None or spec.loader is None:
        raise ImportError(source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


generator = _load_generator_module()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default=str(ROOT / "benchmark_config.yaml"),
        help="Benchmark YAML configuration (default: benchmark_config.yaml)",
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "benchmark_manifest.json"),
        help="Output JSON manifest (default: benchmark_manifest.json)",
    )
    parser.add_argument(
        "--libero-root",
        default=str(ROOT / "libero" / "libero"),
        help="Directory containing bddl_files/ and init_files/",
    )
    parser.add_argument(
        "--verify-reproducibility",
        action="store_true",
        help="Build twice in memory and require byte-identical JSON",
    )
    args = parser.parse_args()

    config = generator.load_benchmark_config(args.config)
    manifest = generator.build_benchmark_manifest(config, args.libero_root)
    serialized = generator.manifest_json(manifest)
    if args.verify_reproducibility:
        repeated = generator.build_benchmark_manifest(config, args.libero_root)
        if generator.manifest_json(repeated) != serialized:
            raise RuntimeError("reproducibility check failed: repeated build differs")

    target = generator.write_manifest(manifest, args.output)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    stats = manifest["statistics"]
    print(f"wrote {stats['total_variants']} evaluation specifications to {target}")
    print(f"tasks={stats['total_tasks']} sha256={digest}")
    if args.verify_reproducibility:
        print("reproducibility=PASS (byte-identical repeated build)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

