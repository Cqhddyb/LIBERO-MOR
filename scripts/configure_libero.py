#!/usr/bin/env python3
"""Create project-local LIBERO paths without importing MuJoCo or prompting.

Some upstream objects resolve assets relative to the package. --assets links
an existing external asset directory at that location without copying it.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, help="Existing LIBERO-Plus assets directory")
    parser.add_argument("--check-assets", action="store_true")
    args = parser.parse_args()
    package = ROOT / "libero" / "libero"
    assets = package / "assets"
    if args.assets:
        source = args.assets.expanduser().resolve(strict=True)
        if not source.is_dir():
            parser.error("--assets must point to a directory")
        if assets.exists() or assets.is_symlink():
            if assets.resolve() != source:
                parser.error(f"{assets} already exists; refusing to replace it")
        else:
            assets.symlink_to(source, target_is_directory=True)
    if args.check_assets:
        required = ("scenes", "textures", "stable_scanned_objects", "stable_hope_objects",
                    "articulated_objects", "turbosquid_objects", "new_objects")
        missing = [name for name in required if not (assets / name).is_dir()]
        if missing:
            parser.error("missing asset directories: " + ", ".join(missing))
    config_dir = Path(os.environ.get("LIBERO_CONFIG_PATH", ROOT / ".cache" / "libero")).expanduser()
    config_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "benchmark_root": str(package),
        "bddl_files": str(package / "bddl_files"),
        "init_states": str(package / "init_files"),
        "assets": str(assets),
        "datasets": str(ROOT / "libero" / "datasets"),
    }
    path = config_dir / "config.yaml"
    if path.exists() and yaml.safe_load(path.read_text()) != config:
        parser.error(f"{path} contains different paths; use a separate LIBERO_CONFIG_PATH")
    path.write_text(yaml.safe_dump(config, sort_keys=True))
    print(f"Configured {path}")
    print(f'Before importing LIBERO, export LIBERO_CONFIG_PATH="{config_dir}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
