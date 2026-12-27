"""Independent physical checker for Codex 068's Pi0.5 language pairs.

This extension consumes the already admitted real-weight traces from Codex 068,
replays the recorded actions in a headless LIBERO environment, and derives the
VLA-Diag strict/strict20/relaxed/weak outcomes from physical predicates and
finger contact.  It never uses ``env.check_success()`` as a score and never
changes the frozen v2 denominator.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import random
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "experiments" / "shared" / "vla-diag-four-suite-core-probes"
CARD = ROOT / "experiments" / "shared" / "codex-041-full-process-diagnostic-card"
for path in (ROOT, CORE, CARD):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from auditable_verifier import make_deterministic_env, run_audited_episode  # noqa: E402
from full_process_card import build_card, canonical_bytes, validate_card  # noqa: E402

PROTOCOL = "vla-diag-codex-069-pi05-language-diagnostic-card-v1"
EXPERIMENT = "codex-069-v2-pi05-language-diagnostic-card"
SEALED_TASKS = frozenset({7, 8, 9})
MOVE_PREDICATES = frozenset({"on", "in", "inside"})
REGION_SUFFIXES = (
    "_contain_region",
    "_cook_region",
    "_heating_region",
    "_top_region",
    "_middle_region",
    "_bottom_region",
    "_left_region",
    "_right_region",
    "_front_region",
    "_back_region",
    "_side_region",
)
EVENT_KEYS = ("route", "first_grasp", "transport", "release", "drop", "regrasp", "recovery", "terminal_hold")


class CheckerError(ValueError):
    pass


def need(condition: bool, message: str) -> None:
    if not condition:
        raise CheckerError(message)


def sha_bytes(value: bytes) -> str:
    return sha256(value).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def canonical(value: Any) -> bytes:
    return json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha_bytes(value if isinstance(value, bytes) else canonical(value))


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckerError(f"cannot read JSON {path}: {exc}") from exc


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CheckerError(f"invalid JSONL {path}:{line_no}") from exc
        need(isinstance(value, dict), f"JSONL row {line_no} is not an object")
        rows.append(value)
    return rows


def load_states(path: Path):
    import numpy as np
    import torch

    try:
        value = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:
        value = torch.load(path, map_location="cpu")
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    states = np.asarray(value)
    return states[None, :] if states.ndim == 1 else states


def parse_problem(bddl_path: Path) -> dict[str, Any]:
    from libero.libero.envs.bddl_utils import robosuite_parse_problem

    parsed = robosuite_parse_problem(str(bddl_path))
    objects = {name for values in parsed.get("objects", {}).values() for name in values}
    fixtures = {name for values in parsed.get("fixtures", {}).values() for name in values}
    predicates = [tuple(str(part) for part in pred) for pred in parsed.get("goal_state", [])]
    need(predicates, f"BDDL has no goal predicates: {bddl_path}")

    def base_region(name: str) -> str:
        value = str(name)
        for suffix in REGION_SUFFIXES:
            if value.endswith(suffix):
                return value[: -len(suffix)]
        return value

    targets: list[str] = []
    receivers: list[str] = []
    for pred in predicates:
        if len(pred) >= 3 and pred[0].lower() in MOVE_PREDICATES:
            if pred[1] in objects or pred[1] in fixtures:
                targets.append(pred[1])
            receiver = base_region(pred[2])
            if receiver in objects or receiver in fixtures:
                receivers.append(receiver)
        elif len(pred) >= 2 and pred[0].lower() in {"close", "open", "turnon", "turnoff"}:
            receiver = base_region(pred[1])
            if receiver in objects or receiver in fixtures:
                receivers.append(receiver)

    if not targets:
        targets = [name for name in parsed.get("obj_of_interest", []) if name in objects]
    if not targets:
        targets = [name for name in parsed.get("obj_of_interest", []) if name in fixtures]
    if not targets:
        targets = sorted(objects or fixtures)
    if not receivers:
        receivers = [name for name in parsed.get("obj_of_interest", []) if name in fixtures]

    # Keep order stable and remove duplicates.  The verifier accepts a fixture
    # target for fixture-only tasks; it is still independently checked by MuJoCo.
    targets = list(dict.fromkeys(targets))
    receivers = list(dict.fromkeys(receivers))
    need(targets, f"could not derive a monitored target from {bddl_path}")
    return {
        "goal_predicates": predicates,
        "primary_targets": targets,
        "allowed_receivers": receivers,
        "language_instruction": " ".join(str(x) for x in parsed.get("language_instruction", [])),
        "objects": sorted(objects),
        "fixtures": sorted(fixtures),
    }


def terminal_state_receipt(env: Any) -> dict[str, Any]:
    import numpy as np

    sim = getattr(env, "sim", None)
    data = getattr(sim, "data", None)
    need(data is not None, "environment has no simulator data")
    fields: dict[str, Any] = {}
    for name in ("qpos", "qvel", "ctrl", "act"):
        value = getattr(data, name, None)
        if value is None:
            continue
        array = np.ascontiguousarray(np.asarray(value))
        fields[name] = {
            "dtype": str(array.dtype),
            "shape": list(array.shape),
            "sha256": sha_bytes(array.tobytes()),
        }
    need(fields, "simulator data has no terminal state fields")
    payload = canonical(fields)
    return {"fields": fields, "sha256": sha_bytes(payload)}


def read_actions(trace_path: Path) -> tuple[list[list[float]], str]:
    import numpy as np

    raw = trace_path.read_bytes()
    actions: list[list[float]] = []
    steps: list[int] = []
    for line_no, row in enumerate(load_jsonl(trace_path), 1):
        need("step" in row and "action" in row, f"trace row {line_no} missing step/action")
        steps.append(int(row["step"]))
        action = np.asarray(row["action"], dtype=np.float32)
        need(action.shape == (7,) and np.isfinite(action).all(), f"invalid action at {trace_path}:{line_no}")
        need(float(np.max(np.abs(action))) <= 1.00001, f"action outside [-1,1] at {trace_path}:{line_no}")
        actions.append(action.tolist())
    need(steps == list(range(len(steps))), f"trace steps are not contiguous: {trace_path}")
    need(len(actions) >= 10, f"trace too short for strict window: {trace_path}")
    return actions, sha_bytes(raw)


def pair_key(row: Mapping[str, Any]) -> tuple[str, int, int, int]:
    key = row.get("pairing_key")
    need(isinstance(key, Mapping), "result pairing_key missing")
    return str(key["suite"]), int(key["task_id"]), int(key["seed_index"]), int(key["init_state_id"])


def manifest_entry_for(row: Mapping[str, Any], entries: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    variant = str(row.get("paired_variant_id", ""))
    need(variant in entries, f"variant {variant!r} absent from source manifest")
    entry = dict(entries[variant])
    need(pair_key(row) == (str(entry["suite"]), int(entry["task_id"]), int(entry["seed_index"]), int(entry["init_state_id"])),
         f"pairing key mismatch for {variant}")
    need(not (entry["suite"] == "libero_object" and int(entry["task_id"]) in SEALED_TASKS),
         "sealed libero_object task entered checker")
    need(row.get("episode_length") == row.get("max_steps") == entry["max_steps"],
         "first-hit/censored trace: no fixed-horizon score (see Codex 095)")
    return entry


def checker_outcomes(score: Mapping[str, Any]) -> tuple[bool, bool | None, bool, bool, list[str]]:
    strict = bool(score["strict"])
    strict20 = score.get("strict20")
    need(strict20 is None or isinstance(strict20, bool), "strict20 must be bool or null")
    relaxed = bool(score["relaxed"])
    weak = strict or relaxed
    reasons: list[str] = []
    if weak and not strict and relaxed:
        reasons = ["benign_collateral"]
    return strict, strict20, relaxed, weak, reasons


def checker_events(score: Mapping[str, Any]) -> dict[str, int | None]:
    # The trace stores actions/proprioception but not planner or release events.
    # Missing events remain null rather than being inferred from endpoint state.
    return {
        "route": None,
        "first_grasp": score.get("grasp_first"),
        "transport": None,
        "release": None,
        "drop": None,
        "regrasp": None,
        "recovery": None,
        "terminal_hold": score.get("strict_first"),
    }


def empty_timing() -> dict[str, Any]:
    return {
        "available": False,
        "wall_s": None,
        "sim_s": None,
        "policy_wait_s": None,
        "p50_latency_ms": None,
        "p95_latency_ms": None,
        "rtf": None,
    }



def policy_runtime_seed(row: Mapping[str, Any]) -> int:
    """Mirror the rollout seed used before each policy/environment reset."""
    token = "|".join((
        "mrb-policy-seed-v1",
        str(row.get("policy_name")),
        str(row["suite"]),
        str(int(row["task_id"])),
        str(int(row["seed_index"])),
        str(int(row["init_state_id"])),
    ))
    seed = int.from_bytes(sha256(token.encode("utf-8")).digest()[:4], "big")
    random.seed(seed)
    import numpy as np
    np.random.seed(seed)
    torch = sys.modules.get("torch")
    if torch is not None:
        try:
            torch.manual_seed(seed)
            if hasattr(torch, "cuda") and torch.cuda.is_available():
                torch.cuda.manual_seed_all(seed)
        except Exception:
            pass
    return seed


def make_replay_env(*, source_entry: Mapping[str, Any], condition: str,
                    schedule_entries: Sequence[Mapping[str, Any]],
                    repo_root: Path, run_seed: int):
    """Mirror Codex 039's exact CPU/no-render environment construction."""
    from libero.libero.envs.env_wrapper import ControlEnv
    from libero.libero.envs.multimodal_perturbations import PerturbationSchedule

    bddl_path = repo_root / "libero" / "libero" / "bddl_files" / str(source_entry["bddl_file"])
    kwargs: dict[str, Any] = {
        "bddl_file_name": str(bddl_path),
        "camera_heights": 1,
        "camera_widths": 1,
        "use_camera_obs": False,
        "has_offscreen_renderer": False,
        "render_gpu_device_id": -1,
        "hard_reset": False,
        "multimodal_seed": int(run_seed),
        "benchmark_distractor_pool": 0,
    }
    if condition == "perturbed":
        kwargs["multimodal_schedule"] = PerturbationSchedule(list(schedule_entries), seed=int(run_seed))
    env = ControlEnv(**kwargs)
    env.seed(int(run_seed))
    return env

def run_one(
    row: Mapping[str, Any],
    *,
    source_entry: Mapping[str, Any],
    repo_root: Path,
    trace_root: Path,
    replay_rows: Mapping[str, Mapping[str, Any]],
    env: Any,
    run_seed: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    import numpy as np

    variant = str(row["paired_variant_id"])
    trace_dir_name = Path(str(row.get("diagnostic_dir", ""))).name
    need(trace_dir_name and trace_dir_name != ".", f"missing diagnostic_dir for {variant}")
    trace_path = trace_root / trace_dir_name / "trace.jsonl"
    need(trace_path.is_file(), f"missing trace {trace_path}")
    actions, trace_sha = read_actions(trace_path)
    need(len(actions) == source_entry["max_steps"], "trace does not cover the fixed horizon")
    replay = replay_rows.get(variant if str(row["condition"]) == "perturbed" else f"clean:{variant}")
    if replay is None:
        replay = replay_rows.get(str(row.get("variant_id")))
    need(replay is not None, f"missing Codex 068 replay row for {row.get('variant_id')}")
    need(replay.get("trace_sha256") == trace_sha, f"trace digest mismatch for {variant}")
    need(bool(replay.get("terminal_state_match")) and bool(replay.get("success_match")),
         f"prior CPU replay gate did not pass for {variant}")

    bddl_path = repo_root / "libero" / "libero" / "bddl_files" / str(source_entry["bddl_file"])
    init_path = repo_root / "libero" / "libero" / "init_files" / str(source_entry["init_states_file"])
    need(bddl_path.is_file() and init_path.is_file(), f"missing source task assets for {variant}")
    problem = parse_problem(bddl_path)
    spec = {
        "episode_id": str(row.get("variant_id")),
        "pair_group_id": "|".join(map(str, pair_key(row))),
        "task_uid": str(source_entry["task_uid"]),
        "suite": str(source_entry["suite"]),
        "init_index": int(source_entry["init_state_id"]),
        # The simulator seed is the manifest run seed; the source entry seed is
        # retained in the result provenance and is not used to reseed ControlEnv.
        "seed": int(run_seed),
        "probe": "s0",
        "dimension": "Language",
        "max_steps": len(actions),
        "instruction": str(row.get("language_instruction") or problem["language_instruction"]),
        "primary_targets": tuple(problem["primary_targets"]),
        "allowed_receivers": tuple(problem["allowed_receivers"]),
        "goal_predicates": tuple(tuple(p) for p in problem["goal_predicates"]),
    }
    states = load_states(init_path)
    init_id = int(source_entry["init_state_id"])
    need(0 <= init_id < len(states), f"init_state_id out of range for {variant}")
    index = {"value": 0}

    def policy_step(_obs: Mapping[str, Any]):
        pos = index["value"]
        need(pos < len(actions), f"checker requested too many actions for {variant}")
        index["value"] += 1
        return np.asarray(actions[pos], dtype=np.float32)

    # The production rollout and Codex 039 CPU replay reset with the original
    # global episode index.  The generic core helper intentionally uses a
    # simpler reset(), so bind this row's index at the host seam.
    original_reset = env.reset
    episode_index = int(source_entry["episode"])

    def reset_with_episode(*args: Any, **kwargs: Any):
        kwargs = dict(kwargs)
        kwargs.setdefault("multimodal_episode_index", episode_index)
        return original_reset(*args, **kwargs)

    env.reset = reset_with_episode
    try:
        policy_runtime_seed(row)
        audited = run_audited_episode(env, spec, states[init_id], policy_step, record_actions=False)
        terminal = terminal_state_receipt(env)
    finally:
        env.reset = original_reset
    need(index["value"] == len(actions), f"checker consumed {index['value']} of {len(actions)} actions for {variant}")
    recorded_terminal = row.get("terminal_state")
    need(isinstance(recorded_terminal, Mapping), f"recorded terminal state missing for {variant}")
    terminal_match = terminal == recorded_terminal
    strict, strict20, relaxed, weak, reasons = checker_outcomes(audited["score"])
    replay_body = {
        "variant_id": str(row.get("variant_id")),
        "trace_sha256": trace_sha,
        "terminal_state_sha256": terminal["sha256"],
        "terminal_state_match": terminal_match,
        "action_count": len(actions),
        "score": dict(audited["score"]),
    }
    replay_sha = digest(replay_body)
    checker_body = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "variant_id": str(row.get("variant_id")),
        "paired_variant_id": variant,
        "condition": str(row["condition"]),
        "admitted": bool(terminal_match),
        "strict": strict if terminal_match else None,
        "strict20": strict20 if terminal_match else None,
        "relaxed": relaxed if terminal_match else None,
        "weak_success": weak if terminal_match else None,
        "weak_success_reasons": reasons if terminal_match else [],
        "events": checker_events(audited["score"]) if terminal_match else {key: None for key in EVENT_KEYS},
        "timing": empty_timing(),
        "trace_sha256": trace_sha,
        "terminal_state_sha256": terminal["sha256"],
        "terminal_state_match": bool(terminal_match),
        "official_success_observed": bool(row.get("success")),
        "checker_score": dict(audited["score"]),
        "task_spec": {
            "bddl_file": str(source_entry["bddl_file"]),
            "init_states_file": str(source_entry["init_states_file"]),
            "primary_targets": list(problem["primary_targets"]),
            "allowed_receivers": list(problem["allowed_receivers"]),
            "goal_predicates": [list(p) for p in problem["goal_predicates"]],
        },
        "replay_sha256": replay_sha,
    }
    checker_body["checker_sha256"] = digest(checker_body)
    checker = dict(checker_body)

    card_row = {
        "episode_id": str(row.get("variant_id")),
        "suite": str(row["suite"]),
        "task_id": str(row["task_id"]),
        "split": "clean" if str(row["condition"]) == "clean" else "robustness",
        "condition": "clean" if str(row["condition"]) == "clean" else "language_paraphrase",
        "status": "scored" if terminal_match else "invalid",
        "strict": checker["strict"],
        "strict20": checker["strict20"],
        "relaxed": checker["relaxed"],
        "weak_success": checker["weak_success"],
        "weak_success_reasons": checker["weak_success_reasons"],
        "events": checker["events"],
        "timing": checker["timing"],
        "ood": {"is_ood": False, "axes": [], "seen_status": "seen"},
        "provenance": {
            "trajectory_sha256": trace_sha,
            "checker_sha256": checker["checker_sha256"],
            "manifest_sha256": str(row["manifest_sha256"]),
            "replay_sha256": replay_sha,
        },
    }
    return checker, card_row


def run_checker(
    *,
    results_path: Path,
    replay_path: Path,
    manifest_path: Path,
    trace_root: Path,
    repo_root: Path,
    out_dir: Path,
) -> dict[str, Any]:
    results = load_jsonl(results_path)
    replay_doc = load_json(replay_path)
    need(isinstance(replay_doc.get("rows"), list), "cpu_replay rows missing")
    replay_rows = {str(r["variant_id"]): r for r in replay_doc["rows"]}
    need(len(replay_rows) == len(replay_doc["rows"]), "duplicate replay IDs")
    manifest = load_json(manifest_path)
    entries = {str(e["variant_id"]): e for e in manifest.get("entries", [])}
    need(entries, "source manifest entries missing")
    manifest_sha = str(results[0].get("manifest_sha256")) if results else ""
    need(len(manifest_sha) == 64, "results manifest sha missing")
    need(all(str(r.get("manifest_sha256")) == manifest_sha for r in results), "mixed manifest sha")
    need(not any(str(r["suite"]) == "libero_object" and int(r["task_id"]) in SEALED_TASKS for r in results),
         "sealed libero_object task appears in results")
    need(len(results) == 24, f"Codex 068 expected 24 rows, got {len(results)}")
    need({str(r["condition"]) for r in results} == {"clean", "perturbed"}, "clean/perturbed pair drift")
    need(sum(str(r["condition"]) == "clean" for r in results) == 12, "clean denominator drift")
    need(sum(str(r["condition"]) == "perturbed" for r in results) == 12, "perturbed denominator drift")

    run_seed = int(manifest.get("seed", manifest.get("benchmark", {}).get("seed", 0)))
    prepared: list[tuple[dict[str, Any], dict[str, Any], int]] = []
    for index, row in enumerate(results, 1):
        need(bool(row.get("execution_valid")) and row.get("error") in (None, {}, ""), f"row {index} is not execution-valid")
        source_entry = manifest_entry_for(row, entries)
        prepared.append((dict(row), source_entry, index))

    out_dir.mkdir(parents=True, exist_ok=False)
    # Match the production/CPU replay lifecycle: one ControlEnv per
    # (condition, BDDL, init-state file, distractor pool) group.  This matters
    # because controller qpos/ctrl/act state is not stored in a pruned init file.
    groups: dict[tuple[str, str, str, int], list[tuple[dict[str, Any], dict[str, Any], int]]] = {}
    order: list[tuple[str, str, str, int]] = []
    for item in prepared:
        row, entry, _ = item
        key = (str(row["condition"]), str(entry["bddl_file"]), str(entry["init_states_file"]), 0)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(item)

    checkers_by_index: dict[int, dict[str, Any]] = {}
    cards_by_index: dict[int, dict[str, Any]] = {}
    for key in order:
        condition = key[0]
        group = groups[key]
        schedule_entries = [entry for _, entry, _ in group] if condition == "perturbed" else []
        env = make_replay_env(
            source_entry=group[0][1], condition=condition,
            schedule_entries=schedule_entries, repo_root=repo_root, run_seed=run_seed,
        )
        try:
            for row, source_entry, index in group:
                checker, card_row = run_one(
                    row, source_entry=source_entry, repo_root=repo_root,
                    trace_root=trace_root, replay_rows=replay_rows,
                    env=env, run_seed=run_seed,
                )
                checkers_by_index[index] = checker
                cards_by_index[index] = card_row
                print(f"[{index:02d}/24] {row['variant_id']} strict={checker['strict']} strict20={checker['strict20']} relaxed={checker['relaxed']}", flush=True)
        finally:
            env.close()
    checkers = [checkers_by_index[index] for _, _, index in prepared]
    card_rows = [cards_by_index[index] for _, _, index in prepared]

    checker_jsonl = out_dir / "checker_receipts.jsonl"
    checker_jsonl.write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in checkers), encoding="utf-8")
    episode_jsonl = out_dir / "episodes.jsonl"
    episode_jsonl.write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in card_rows), encoding="utf-8")

    identity = {
        "model": "Pi0.5",
        "backend": "LIBERO v2 language paraphrase independent physical checker",
        "run_id": EXPERIMENT,
        "native_vla_leaderboard": False,
        "official_aspire_score_claimed": False,
        "sealed_holdout_touched": False,
        "source_manifest_sha256": manifest_sha,
        "checker_protocol_sha256": digest(PROTOCOL),
    }
    artifacts = [
        {"path": str(results_path), "sha256": sha_file(results_path)},
        {"path": str(replay_path), "sha256": sha_file(replay_path)},
        {"path": str(manifest_path), "sha256": sha_file(manifest_path)},
        {"path": str(checker_jsonl), "sha256": sha_file(checker_jsonl)},
        {"path": str(episode_jsonl), "sha256": sha_file(episode_jsonl)},
    ]
    task_keys = sorted({f"{r['suite']}::{r['task_id']}" for r in card_rows})
    card = build_card(
        card_rows,
        identity=identity,
        source_artifacts=artifacts,
        manifest_task_keys=task_keys,
        evidence={
            "protocol": PROTOCOL,
            "score_boundary": {
                "physical_trials": len(card_rows),
                "model_scores": len(card_rows),
                "official_score_imported": False,
                "native_vla_leaderboard": False,
            },
            "independent_checker": True,
            "cpu_no_render_replay": True,
            "strict_outcomes_are_not_env_check_success": True,
            "sealed_holdout_touched": False,
        },
    )
    validate_card(card)
    (out_dir / "diagnostic_card.json").write_bytes(canonical_bytes(card) + b"\n")
    receipt = {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "status": "admitted" if all(x["status"] == "scored" for x in card_rows) else "partial",
        "rows": len(card_rows),
        "scored": sum(x["status"] == "scored" for x in card_rows),
        "invalid": sum(x["status"] == "invalid" for x in card_rows),
        "strict": sum(x["strict"] is True for x in card_rows),
        "strict20": sum(x["strict20"] is True for x in card_rows),
        "strict20_followed": sum(x["strict20"] is not None for x in card_rows),
        "relaxed": sum(x["relaxed"] is True for x in card_rows),
        "weak_success": sum(x["weak_success"] is True for x in card_rows),
        "manifest_sha256": manifest_sha,
        "diagnostic_card_sha256": sha_file(out_dir / "diagnostic_card.json"),
        "checker_receipts_sha256": sha_file(checker_jsonl),
        "episodes_sha256": sha_file(episode_jsonl),
        "score_boundary": {
            "physical_trials": len(card_rows),
            "model_scores": len(card_rows),
            "official_score_imported": False,
            "native_vla_leaderboard": False,
        },
        "sealed_holdout_touched": False,
    }
    receipt["receipt_sha256"] = digest(receipt)
    (out_dir / "checker_run.json").write_bytes(canonical_bytes(receipt) + b"\n")
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--trace-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = run_checker(
        results_path=args.results.resolve(),
        replay_path=args.replay.resolve(),
        manifest_path=args.manifest.resolve(),
        trace_root=args.trace_root.resolve(),
        repo_root=args.repo_root.resolve(),
        out_dir=args.out_dir.resolve(),
    )
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
