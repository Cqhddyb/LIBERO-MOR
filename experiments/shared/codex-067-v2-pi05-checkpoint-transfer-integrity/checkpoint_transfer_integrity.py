"""Fail-closed full-manifest verification for a transferred OpenPI checkpoint.

Codex 057's marker check is necessary but not sufficient: a directory with only
manifest.ocdbt, _METADATA and _sharding can pass while large OCDBT shard files
are still being copied.  This experiment creates a source manifest and verifies
an independent target against the exact relative file set, byte sizes and
SHA-256 hashes before any real-weight rollout is allowed.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-v2-pi05-checkpoint-transfer-integrity-v1"
EXPERIMENT = "codex-067-v2-pi05-checkpoint-transfer-integrity"
SCORE_BOUNDARY = {
    "physical_trials": 0,
    "model_scores": 0,
    "official_score_imported": False,
    "native_vla_leaderboard": False,
}
REQUIRED_MARKERS = (
    "params/manifest.ocdbt",
    "params/_METADATA",
    "params/_sharding",
)


class IntegrityError(ValueError):
    pass


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise IntegrityError(message)


def _sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _digest(files: Sequence[Mapping[str, Any]]) -> str:
    body = [
        {"path": str(item["path"]), "size": int(item["size"]), "sha256": str(item["sha256"])}
        for item in files
    ]
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(raw).hexdigest()


def collect_manifest(checkpoint: Path) -> dict[str, Any]:
    checkpoint = checkpoint.expanduser().resolve()
    _need(checkpoint.is_dir(), "checkpoint must be a directory")
    _need(not checkpoint.name.endswith(".partial"), "partial checkpoint directory is not admissible")
    files: list[dict[str, Any]] = []
    for path in sorted(item for item in checkpoint.rglob("*") if item.is_file()):
        relative = path.relative_to(checkpoint).as_posix()
        files.append({"path": relative, "size": path.stat().st_size, "sha256": _sha256(path)})
    by_path = {str(item["path"]): item for item in files}
    missing = [name for name in REQUIRED_MARKERS if name not in by_path]
    _need(not missing, f"checkpoint missing required markers: {missing}")
    return {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "checkpoint_path_name": checkpoint.name,
        "checkpoint_file_count": len(files),
        "checkpoint_total_bytes": sum(int(item["size"]) for item in files),
        "files": files,
        "checkpoint_digest": _digest(files),
    }


def _load_expected(value: Mapping[str, Any]) -> list[dict[str, Any]]:
    files = value.get("files")
    _need(isinstance(files, list) and files, "expected manifest files must be non-empty")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in files:
        _need(isinstance(item, Mapping), "expected manifest file must be an object")
        path = str(item.get("path", ""))
        _need(path and path not in seen and not Path(path).is_absolute(), "invalid or duplicate expected path")
        size = item.get("size")
        digest = item.get("sha256")
        _need(isinstance(size, int) and size >= 0, f"invalid size for {path}")
        _need(isinstance(digest, str) and len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest), f"invalid sha256 for {path}")
        seen.add(path)
        normalized.append({"path": path, "size": size, "sha256": digest})
    normalized.sort(key=lambda item: item["path"])
    expected_digest = value.get("checkpoint_digest")
    _need(expected_digest == _digest(normalized), "expected manifest digest drift")
    return normalized


def verify_checkpoint(*, checkpoint: Path, expected: Mapping[str, Any]) -> dict[str, Any]:
    actual = collect_manifest(checkpoint)
    expected_files = _load_expected(expected)
    actual_files = actual["files"]
    if actual_files != expected_files:
        expected_by_path = {str(item["path"]): item for item in expected_files}
        actual_by_path = {str(item["path"]): item for item in actual_files}
        missing = sorted(set(expected_by_path) - set(actual_by_path))
        extra = sorted(set(actual_by_path) - set(expected_by_path))
        mismatched = sorted(
            path for path in set(expected_by_path) & set(actual_by_path)
            if expected_by_path[path] != actual_by_path[path]
        )
        raise IntegrityError(
            f"checkpoint manifest mismatch: missing={missing}, extra={extra}, mismatched={mismatched}"
        )
    return {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "passed",
        "checkpoint_path_name": actual["checkpoint_path_name"],
        "checkpoint_file_count": actual["checkpoint_file_count"],
        "checkpoint_total_bytes": actual["checkpoint_total_bytes"],
        "checkpoint_digest": actual["checkpoint_digest"],
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "sealed_holdout_touched": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--write-manifest", type=Path)
    parser.add_argument("--expected-manifest", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    manifest = collect_manifest(args.checkpoint)
    if args.write_manifest:
        args.write_manifest.parent.mkdir(parents=True, exist_ok=True)
        args.write_manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    receipt = manifest
    if args.expected_manifest:
        expected = json.loads(args.expected_manifest.read_text(encoding="utf-8"))
        receipt = verify_checkpoint(checkpoint=args.checkpoint, expected=expected)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt.get("status", "manifested"), "checkpoint_digest": receipt["checkpoint_digest"], "files": receipt.get("checkpoint_file_count")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
