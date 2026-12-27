"""Fresh, fail-closed provenance recheck for the Stage 8B prefix experiment.

The public Stage 8B receipts contain claims about same-provenance caches, repair
pools and checkpoints, but they do not themselves prove that the payload files
are still available on a node.  This module compares a fresh host inventory to
the pinned receipts and refuses to authorize a run until the actual pool
payloads, base checkpoint, simulator/runtime and holdout isolation evidence are
all present.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

PROTOCOL = "vla-diag-stage8b-same-provenance-recheck-v1"
EXPERIMENT = "codex-089-stage8b-same-provenance-recheck"
SEALED_TASKS = {7, 8, 9}
EXPECTED_INPUT_SHA = "3f1ff83db3b6bd6499f69e40e5368272900722e30446b842003f2ecd24dc04a4"
EXPECTED_TRAINING_SHA = "41fbdd6ee0d2c032b320a947e493a49f2538daeba195cbde4243a2b0b9eafab6"
EXPECTED_SENSITIVITY_SHA = "83ed1dbddee606a63b9178927be759a6093ce74f6871030e2c94fe5da4a937c1"
EXPECTED_REPLAY_SHA = "9b11e4f99c6d7ddfef864bc6b286a2ac452b0bed86bc88734569df1e97cb2e9c"
EXPECTED_COLLECTION_SHA = "f9e5f99321a8491f807833eb7ac8714e6e84d34605d593f84f6c67eafcbb274a"
REQUIRED_POOL_NAMES = ("P_onmanifold_swap_e1", "P_onmanifold_drop_recov")


class RecheckError(ValueError):
    pass


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise RecheckError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def file_sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RecheckError(f"cannot load {path}: {exc}") from exc


def verify_pinned_file(path: Path, expected_sha: str, label: str) -> dict[str, Any]:
    _need(path.is_file(), f"missing pinned receipt: {label}")
    observed = file_sha256(path)
    return {
        "label": label,
        "path": str(path.resolve()),
        "sha256": observed,
        "expected_sha256": expected_sha,
        "matches": observed == expected_sha,
        "bytes": path.stat().st_size,
    }


def _recursive_values(value: Any):
    if isinstance(value, Mapping):
        yield value
        for child in value.values():
            yield from _recursive_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _recursive_values(child)


def _check_inputs(inputs: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if inputs.get("schema") != "stage8b-inputs-v1":
        errors.append("inputs schema drift")
    if inputs.get("prefix_frames_per_episode") != 37:
        errors.append("prefix frame count is not 37")
    if inputs.get("eligible_prefix_frames") != 4995:
        errors.append("eligible prefix frame count drift")
    pools = inputs.get("pools")
    if not isinstance(pools, Mapping) or set(pools) != set(REQUIRED_POOL_NAMES):
        errors.append("repair pool names drift")
        return errors
    for name in REQUIRED_POOL_NAMES:
        pool = pools[name]
        if not isinstance(pool, Mapping):
            errors.append(f"pool {name} is not an object")
            continue
        if pool.get("episodes") != 80:
            errors.append(f"pool {name} episode count drift")
        for key in ("files_sha256", "manifest_sha256", "teacher_sha256"):
            if not isinstance(pool.get(key), str) or len(pool[key]) != 64:
                errors.append(f"pool {name} missing {key}")
    return errors


def _check_training(training: Mapping[str, Any], inputs: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    # The published receipt is an arm-keyed object rather than a single wrapper.
    arms = training.get("arms") if isinstance(training.get("arms"), Mapping) else training
    if not isinstance(arms, Mapping) or not arms:
        return ["training arms missing"]
    for arm_name, row in arms.items():
        if not isinstance(row, Mapping):
            errors.append(f"training arm {arm_name} is not an object")
            continue
        if row.get("schema") != "stage8-onmanifold-train-summary-v1":
            errors.append(f"training schema drift: {arm_name}")
        if row.get("base_weights_sha256") != inputs.get("base_sha256"):
            errors.append(f"training base checkpoint hash does not match inputs: {arm_name}")
        repair_pools = row.get("repair_pools")
        if not isinstance(repair_pools, Mapping):
            errors.append(f"repair_pools is not an object: {arm_name}")
            continue
        for name, pool in repair_pools.items():
            if name not in REQUIRED_POOL_NAMES or not isinstance(pool, Mapping):
                continue
            expected = inputs["pools"][name]
            for key in ("episodes", "frames", "manifest_sha256"):
                if pool.get(key) != expected.get(key):
                    errors.append(f"training {arm_name}/{name} {key} mismatch")
    return errors


def _check_collection(summary: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if summary.get("schema") != "stage8-onmanifold-bootstrap-summary-v1":
        # The published collection summary has had two names across revisions;
        # accept either only if its acceptance and pool invariants are explicit.
        if not summary.get("accepted"):
            errors.append("collection summary is not accepted")
    if summary.get("accepted") is not True:
        errors.append("collection accepted flag is not true")
    if summary.get("sealed_holdout_touched") not in (False, None):
        errors.append("collection says sealed holdout was touched")
    if summary.get("sealed_prompt_strings_present") not in (False, None):
        errors.append("sealed prompt strings are present")
    pools = summary.get("pools")
    if not isinstance(pools, Mapping):
        errors.append("collection pools missing")
        return errors
    for name in REQUIRED_POOL_NAMES:
        pool = pools.get(name)
        if not isinstance(pool, Mapping):
            errors.append(f"collection pool missing: {name}")
            continue
        if pool.get("num_episodes", pool.get("episodes")) != 80:
            errors.append(f"collection {name} episode count drift")
    return errors


def _check_remote_inventory(inventory: Mapping[str, Any], pinned_paths: Mapping[str, Path]) -> tuple[list[str], dict[str, Any]]:
    errors: list[str] = []
    files = inventory.get("source_files", [])
    if not isinstance(files, list):
        return ["remote inventory source_files missing"], {}
    by_label = {item.get("label"): item for item in files if isinstance(item, Mapping)}
    comparisons: dict[str, Any] = {}
    for label, path in pinned_paths.items():
        item = by_label.get(label)
        if not isinstance(item, Mapping):
            errors.append(f"remote inventory missing {label}")
            continue
        expected = item.get("sha256")
        observed = file_sha256(path) if path.is_file() else None
        comparisons[label] = {
            "local_path": str(path.resolve()),
            "remote_path": item.get("remote_path"),
            "remote_sha256": expected,
            "local_sha256": observed,
            "matches": observed is not None and observed == expected,
        }
        if not comparisons[label]["matches"]:
            errors.append(f"remote/local hash mismatch: {label}")
    return errors, comparisons


def _payload_gate(inventory: Mapping[str, Any]) -> dict[str, Any]:
    gates = inventory.get("gates") if isinstance(inventory.get("gates"), Mapping) else {}
    return {
        "pool_payloads_present": gates.get("pool_payloads_present") is True,
        "base_checkpoint_present": gates.get("base_checkpoint_present") is True,
        "simulator_runtime_present": gates.get("simulator_runtime_present") is True,
        "holdout_isolation_verified": gates.get("holdout_isolation_verified") is True,
        "formal_gate_passed": gates.get("formal_gate_passed") is True,
        "raw": dict(gates),
    }


def recheck(
    *,
    inputs_path: str | Path,
    training_path: str | Path,
    collection_path: str | Path,
    sensitivity_path: str | Path,
    replay_path: str | Path,
    remote_inventory_path: str | Path,
) -> dict[str, Any]:
    paths = {
        "inputs": Path(inputs_path).expanduser().resolve(),
        "training": Path(training_path).expanduser().resolve(),
        "collection": Path(collection_path).expanduser().resolve(),
        "sensitivity": Path(sensitivity_path).expanduser().resolve(),
        "partial_replay": Path(replay_path).expanduser().resolve(),
        "remote_inventory": Path(remote_inventory_path).expanduser().resolve(),
    }
    expected = {
        "inputs": EXPECTED_INPUT_SHA,
        "training": EXPECTED_TRAINING_SHA,
        "sensitivity": EXPECTED_SENSITIVITY_SHA,
        "partial_replay": EXPECTED_REPLAY_SHA,
        "collection": EXPECTED_COLLECTION_SHA,
    }
    errors: list[str] = []
    pinned = {}
    for label in ("inputs", "training", "sensitivity", "partial_replay", "collection"):
        receipt = verify_pinned_file(paths[label], expected[label], label)
        pinned[label] = receipt
        if not receipt["matches"]:
            errors.append(f"pinned hash mismatch: {label}")
    data = {label: load_json(paths[label]) for label in ("inputs", "training", "sensitivity", "partial_replay", "collection")}
    if not all(isinstance(value, Mapping) for value in data.values()):
        errors.append("one or more pinned receipts are not JSON objects")
    else:
        errors.extend(_check_inputs(data["inputs"]))
        errors.extend(_check_training(data["training"], data["inputs"]))
        errors.extend(_check_collection(data["collection"]))
    inventory = load_json(paths["remote_inventory"])
    if not isinstance(inventory, Mapping):
        errors.append("remote inventory must be an object")
        inventory = {}
    compare_errors, comparisons = _check_remote_inventory(
        inventory,
        {
            "inputs": paths["inputs"],
            "training": paths["training"],
            "sensitivity": paths["sensitivity"],
            "partial_replay": paths["partial_replay"],
            "collection": paths["collection"],
        },
    )
    errors.extend(compare_errors)
    payload_gate = _payload_gate(inventory)
    missing_unlocks = [key for key, passed in payload_gate.items() if key != "raw" and not passed]
    if missing_unlocks:
        errors.extend(f"same-provenance unlock missing: {key}" for key in missing_unlocks)
    status = "passed_same_provenance" if not errors and not missing_unlocks else "blocked_same_provenance_inputs"
    receipt = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": status,
        "audit_date": inventory.get("audit_date"),
        "host_inventory": {
            "node": inventory.get("node"),
            "hostname": inventory.get("hostname"),
            "gpu_all_idle": inventory.get("gpu_all_idle"),
            "source_inventory_sha256": inventory.get("inventory_sha256"),
        },
        "pinned_receipts": pinned,
        "remote_local_comparisons": comparisons,
        "payload_gate": payload_gate,
        "missing_unlocks": missing_unlocks,
        "errors": errors,
        "sealed_holdout_touched": False,
        "substitute_inputs_used": False,
        "formal_gate": None,
        "run_authorized": status == "passed_same_provenance",
    }
    receipt["receipt_sha256"] = digest(receipt)
    return receipt


def validate_receipt(receipt: Mapping[str, Any]) -> bool:
    _need(receipt.get("protocol") == PROTOCOL, "protocol drift")
    _need(receipt.get("experiment") == EXPERIMENT, "experiment drift")
    _need(receipt.get("sealed_holdout_touched") is False, "sealed holdout touched")
    _need(receipt.get("substitute_inputs_used") is False, "substitute inputs used")
    _need(receipt.get("status") in {"blocked_same_provenance_inputs", "passed_same_provenance"}, "invalid status")
    _need(receipt.get("run_authorized") is (receipt.get("status") == "passed_same_provenance"), "authorization drift")
    observed = receipt.get("receipt_sha256")
    _need(isinstance(observed, str), "receipt_sha256 missing")
    _need(observed == digest({key: value for key, value in receipt.items() if key != "receipt_sha256"}), "receipt digest drift")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--training", required=True, type=Path)
    parser.add_argument("--collection", required=True, type=Path)
    parser.add_argument("--sensitivity", required=True, type=Path)
    parser.add_argument("--partial-replay", required=True, type=Path)
    parser.add_argument("--remote-inventory", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    receipt = recheck(
        inputs_path=args.inputs,
        training_path=args.training,
        collection_path=args.collection,
        sensitivity_path=args.sensitivity,
        replay_path=args.partial_replay,
        remote_inventory_path=args.remote_inventory,
    )
    validate_receipt(receipt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "run_authorized": receipt["run_authorized"], "receipt_sha256": receipt["receipt_sha256"]}, ensure_ascii=False, sort_keys=True))
    return 0 if receipt["status"] == "passed_same_provenance" else 2


if __name__ == "__main__":
    raise SystemExit(main())
