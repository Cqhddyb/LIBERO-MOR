"""Record immutable provenance for the public OpenPI Pi0.5 checkpoint."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


REQUIRED_RELATIVE = (
    "params/manifest.ocdbt",
    "params/_METADATA",
    "params/_sharding",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def checkpoint_digest(files: list[dict[str, Any]]) -> str:
    body = [{"path": item["path"], "size": item["size"], "sha256": item["sha256"]} for item in files]
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def git_revision(path: Path) -> str | None:
    try:
        value = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return value or None


def build(*, checkpoint: Path, openpi_repo: Path, config_name: str) -> dict[str, Any]:
    checkpoint = checkpoint.resolve(strict=True)
    if checkpoint.name.endswith(".partial"):
        raise ValueError("partial checkpoint directory is not admissible")
    if not checkpoint.is_dir():
        raise ValueError("checkpoint must be a directory")
    files = []
    for path in sorted(p for p in checkpoint.rglob("*") if p.is_file()):
        rel = path.relative_to(checkpoint).as_posix()
        files.append({"path": rel, "size": path.stat().st_size, "sha256": sha256_file(path)})
    by_path = {item["path"]: item for item in files}
    missing = [name for name in REQUIRED_RELATIVE if name not in by_path]
    if missing:
        raise ValueError(f"checkpoint missing required files: {missing}")
    return {
        "protocol": "vla-diag-v2-pi05-checkpoint-provenance-v1",
        "checkpoint_kind": "public_openpi_jax",
        "checkpoint_path_name": checkpoint.name,
        "checkpoint_file_count": len(files),
        "checkpoint_total_bytes": sum(int(item["size"]) for item in files),
        "checkpoint_digest": checkpoint_digest(files),
        "files": files,
        "openpi_repo": str(openpi_repo.resolve()),
        "openpi_revision": git_revision(openpi_repo.resolve()),
        "config_name": config_name,
        "historical_pytorch_conversion_is_distinct": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--openpi-repo", type=Path, required=True)
    parser.add_argument("--config-name", default="pi05_libero")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    value = build(checkpoint=args.checkpoint, openpi_repo=args.openpi_repo, config_name=args.config_name)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "passed", "checkpoint_digest": value["checkpoint_digest"], "files": value["checkpoint_file_count"], "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
