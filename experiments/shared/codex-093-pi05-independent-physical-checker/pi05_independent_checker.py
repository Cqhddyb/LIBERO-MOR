"""Independent strict/relaxed checker for Codex-063 Pi0.5 traces.

This checker replays recorded actions on headless LIBERO physics and owns the
strict/strict20/relaxed/weak labels. It never calls ``env.check_success()`` to
produce a label. Goal predicates are parsed from the task BDDL and contact
hygiene is measured by the independent FourSuiteFingerMonitor.

The script is intentionally separate from the original GPU evaluator and from
its observed-success field. Official success and the existing CPU replay
receipt are evidence used for parity auditing only.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
import sys
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

PROTOCOL = "vla-diag-pi05-independent-physical-checker-v1"
EXPERIMENT = "codex-093-pi05-independent-physical-checker"
SEALED_LIBERO_OBJECT_TASKS = frozenset({7, 8, 9})
SCORE_BOUNDARY = {
    "official_score_imported": False,
    "vla_diag_score_emitted": False,
    "native_vla_leaderboard": False,
}


class CheckerError(ValueError):
    """Raised when a checker input is incomplete or unsafe."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise CheckerError(message)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(_canonical(value)).hexdigest()


def file_digest(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckerError(f"cannot load JSON {path}: {exc}") from exc


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CheckerError(f"invalid JSONL {path}:{number}: {exc}") from exc
        if not isinstance(value, Mapping):
            raise CheckerError(f"JSONL row is not an object: {path}:{number}")
        rows.append(dict(value))
    return rows


def _tokenize_bddl(text: str) -> list[str]:
    return re.findall(r"\(|\)|[^\s()]+", text)


def _parse_tokens(tokens: Sequence[str], index: int = 0) -> tuple[Any, int]:
    if index >= len(tokens) or tokens[index] != "(":
        raise CheckerError("malformed BDDL expression")
    index += 1
    values: list[Any] = []
    while index < len(tokens) and tokens[index] != ")":
        if tokens[index] == "(":
            child, index = _parse_tokens(tokens, index)
            values.append(child)
        else:
            values.append(tokens[index])
            index += 1
    if index >= len(tokens):
        raise CheckerError("unbalanced BDDL expression")
    return values, index + 1


def _find_section(expr: Any, name: str) -> list[Any] | None:
    if isinstance(expr, list):
        if expr and str(expr[0]).lower() == name.lower():
            return expr
        for child in expr:
            found = _find_section(child, name)
            if found is not None:
                return found
    return None


def _goal_atoms(goal_section: Sequence[Any]) -> list[list[str]]:
    if len(goal_section) < 2:
        return []
    body = goal_section[1]
    atoms: list[Any]
    if isinstance(body, list) and body and str(body[0]).lower() == "and":
        atoms = list(body[1:])
    else:
        atoms = [body]
    result: list[list[str]] = []
    for atom in atoms:
        if isinstance(atom, list) and len(atom) >= 2 and all(isinstance(x, str) for x in atom):
            result.append([str(atom[0]).lower(), *[str(x) for x in atom[1:]]])
    return result


_REGION_SUFFIXES = (
    "_contain_region",
    "_cook_region",
    "_heating_region",
    "_top_region",
    "_bottom_region",
    "_middle_region",
    "_front_region",
    "_other_object_region",
    "_target_object_region",
    "_top_side",
)


def _contact_instance(name: str) -> str:
    text = str(name)
    for suffix in _REGION_SUFFIXES:
        if text.endswith(suffix):
            return text[: -len(suffix)]
    return text


def parse_bddl_semantics(path: Path) -> dict[str, Any]:
    """Parse only the formal goal section; no official evaluator is imported."""
    text = path.read_text(encoding="utf-8")
    tokens = _tokenize_bddl(text)
    root, end = _parse_tokens(tokens)
    _need(end == len(tokens), f"trailing BDDL tokens in {path}")
    goal_section = _find_section(root, ":goal")
    _need(goal_section is not None, f"BDDL goal section missing: {path}")
    predicates = _goal_atoms(goal_section)
    _need(predicates, f"BDDL goal predicates missing: {path}")
    primary: list[str] = []
    receivers: list[str] = []
    for predicate in predicates:
        if len(predicate) >= 2:
            candidate = _contact_instance(predicate[1])
            if candidate not in primary:
                primary.append(candidate)
        if predicate[0] in {"on", "in"} and len(predicate) >= 3:
            candidate = _contact_instance(predicate[2])
            if candidate not in receivers:
                receivers.append(candidate)
    return {
        "bddl_relative_path": path.as_posix(),
        "bddl_sha256": file_digest(path),
        "goal_predicates": predicates,
        "primary_targets": primary,
        "allowed_receivers": receivers,
        "semantics_owner": "codex-093 BDDL parser + independent contact monitor",
    }


def _read_trace(path: Path) -> list[dict[str, Any]]:
    rows = _load_jsonl(path)
    for index, row in enumerate(rows):
        _need(type(row.get("action")) is list, f"trace action missing at {path}:{index}")
        _need(int(row.get("step", -1)) == index, f"trace step is not contiguous at {path}:{index}")
    return rows


def _policy_runtime_seed(row: Mapping[str, Any]) -> int | None:
    policy_name = row.get("policy_name")
    required = (policy_name, row.get("suite"), row.get("task_id"), row.get("seed_index"), row.get("init_state_id"))
    if any(value is None for value in required):
        return None
    token = "|".join(("mrb-policy-seed-v1", str(policy_name), str(row["suite"]), str(int(row["task_id"])), str(int(row["seed_index"])), str(int(row["init_state_id"]))))
    seed = int.from_bytes(sha256(token.encode("utf-8")).digest()[:4], "big")
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except Exception:
        pass
    return seed


def _configure_libero_config(libero_root: Path) -> None:
    """Avoid LIBERO's interactive first-import prompt in a worker process."""
    config_root = Path(os.environ.get("VLA_DIAG_LIBERO_CONFIG", "/tmp/vla_diag_codex093_libero_config"))
    config_root.mkdir(parents=True, exist_ok=True)
    config = {
        "benchmark_root": str(libero_root),
        "bddl_files": str(libero_root / "bddl_files"),
        "init_states": str(libero_root / "init_files"),
        "datasets": str(libero_root / "datasets"),
        "assets": str(libero_root / "assets"),
    }
    (config_root / "config.yaml").write_text("\n".join(f"{key}: {value}" for key, value in config.items()) + "\n", encoding="utf-8")
    os.environ["LIBERO_CONFIG_PATH"] = str(config_root)


def _entry_key(entry: Mapping[str, Any]) -> tuple[Any, ...]:
    return (entry.get("suite"), entry.get("task_id"), entry.get("init_state_id"), entry.get("seed_index"))


def _base_imports(repo_root: Path):
    scripts = repo_root / "scripts"
    verifier_dir = repo_root / "experiments/shared/vla-diag-four-suite-core-probes"
    replay_dir = repo_root / "experiments/shared/codex-039-pi05-openpi-compat"
    for path in (repo_root, scripts, verifier_dir, replay_dir):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    from execute_benchmark import _load_states, required_distractor_pool
    from replay_cpu import _make_replay_env, _step_env, terminal_state_receipt
    from auditable_verifier import FourSuiteFingerMonitor, eval_predicate_conjunction, score_episode_events
    return _load_states, required_distractor_pool, _make_replay_env, _step_env, terminal_state_receipt, FourSuiteFingerMonitor, eval_predicate_conjunction, score_episode_events


def check_row(
    *,
    row: Mapping[str, Any],
    entry: Mapping[str, Any],
    schedule_entries: Sequence[Mapping[str, Any]],
    trace_path: Path,
    libero_root: Path,
    imports: tuple[Any, ...],
) -> dict[str, Any]:
    _load_states, _required_pool, _make_replay_env, _step_env, terminal_state_receipt, FingerMonitor, eval_predicate_conjunction, score_episode_events = imports
    suite = str(row["suite"])
    task_id = int(row["task_id"])
    _need(not (suite == "libero_object" and task_id in SEALED_LIBERO_OBJECT_TASKS), "sealed LIBERO object task")
    _need(_entry_key(row) == _entry_key(entry), "source task or init mismatch")
    semantics = parse_bddl_semantics(libero_root / "bddl_files" / str(entry["bddl_file"]))
    trace = _read_trace(trace_path)
    condition = str(row["condition"])
    env = _make_replay_env(
        entry=dict(entry),
        condition=condition,
        schedule_entries=[dict(item) for item in schedule_entries],
        libero_root=libero_root,
        run_seed=int(entry["seed"]),
    )
    try:
        init_states = _load_states(libero_root / "init_files" / str(entry["init_states_file"]))
        _policy_runtime_seed(row)
        env.reset(multimodal_episode_index=int(entry["episode"]))
        if condition == "perturbed":
            active = env.get_task_variant()
            _need(str(active.get("variant_id")) == str(entry["variant_id"]), "perturbation variant mismatch")
        env.set_wait_phase(True)
        obs = env.set_init_state(init_states[int(entry["init_state_id"])])
        for _ in range(10):
            obs, terminated = _step_env(env, np.array([0, 0, 0, 0, 0, 0, -1], dtype=np.float32))
            _need(not terminated, "environment terminated during settling")
        env.set_wait_phase(False)
        if hasattr(env, "on_wait_complete"):
            obs = env.on_wait_complete(obs)
        monitor = FingerMonitor(env, ordered_candidates=semantics["primary_targets"])
        goals: list[bool] = []
        contacts: list[dict[str, int]] = []
        for item in trace:
            action = np.asarray(item["action"], dtype=np.float32).reshape(-1)
            _need(action.shape == (7,) and np.isfinite(action).all(), "invalid action in trace")
            _step_env(env, action)
            goals.append(bool(eval_predicate_conjunction(env, semantics["goal_predicates"])))
            frame, _stable = monitor.observe(int(item["step"]) + 1)
            contacts.append(frame)
        score = score_episode_events(
            goals,
            contacts,
            primary_targets=semantics["primary_targets"],
            allowed_receivers=semantics["allowed_receivers"],
        )
        # First-hit traces cannot answer endpoint or follow-up questions. Never
        # promote a single true frame to weak success, even on full horizons.
        _need(len(trace) == row["episode_length"] <= entry["max_steps"], "trace length drift")
        complete = len(trace) == entry["max_steps"]
        if not complete:
            for key in ("strict", "relaxed", "relaxed_only", "strict20", "goal_maintained",
                        "endpoint_strict_loss", "goal20", "relaxed20"):
                score[key] = None
            score["followed"] = False
        score["weak"] = None
        score["weak_reason"] = "motion_audit_required" if complete else "censored_at_first_hit"
        terminal = terminal_state_receipt(env)
        recorded_terminal = row.get("terminal_state")
        terminal_match = terminal == recorded_terminal
        return {
            "variant_id": row.get("variant_id"),
            "paired_variant_id": row.get("paired_variant_id"),
            "suite": suite,
            "task_id": task_id,
            "task_name": row.get("task_name"),
            "condition": condition,
            "perturbation": row.get("perturbation"),
            "trace_path": str(trace_path),
            "trace_steps": len(trace),
            "max_steps": entry["max_steps"],
            "semantics": semantics,
            "goal_true_frames": sum(goals),
            "goal_first": next((index + 1 for index, flag in enumerate(goals) if flag), None),
            "first_grasp": {
                "label": monitor.first_grasp_label,
                "instance": monitor.first_grasp_instance,
                "step": monitor.first_grasp_step,
            },
            "score": score,
            "terminal_state_exact": bool(terminal_match),
            "recorded_terminal_state_present": recorded_terminal is not None,
            "terminal_state_sha256": terminal.get("sha256"),
            "recorded_terminal_state_sha256": recorded_terminal.get("sha256") if isinstance(recorded_terminal, Mapping) else None,
            "independent_checker": "bddl_goal_predicates_plus_four_suite_finger_monitor",
        }
    finally:
        env.close()


def run_check(
    *,
    results_path: Path,
    source_manifest_path: Path,
    trace_root: Path,
    libero_root: Path,
    limit: int | None = None,
) -> dict[str, Any]:
    results = _load_jsonl(results_path)
    source_manifest = _load_json(source_manifest_path)
    _need(isinstance(source_manifest, Mapping), "source manifest must be an object")
    entries = source_manifest.get("entries")
    _need(isinstance(entries, list), "source manifest entries missing")
    by_variant = {str(item["variant_id"]): item for item in entries if isinstance(item, Mapping) and item.get("variant_id")}
    _need(by_variant, "source manifest has no variant entries")
    selected = [row for row in results if bool(row.get("execution_valid"))]
    if limit is not None:
        selected = selected[: int(limit)]
    _need(selected, "no execution-valid rows selected")
    for row in selected:
        _need(not (row.get("suite") == "libero_object" and int(row.get("task_id", -1)) in SEALED_LIBERO_OBJECT_TASKS), "sealed task in results")
    _configure_libero_config(libero_root)
    repo_root = libero_root.parent.parent.resolve()
    imports = _base_imports(repo_root)
    grouped: dict[tuple[Any, ...], list[Mapping[str, Any]]] = defaultdict(list)
    for entry in entries:
        if isinstance(entry, Mapping):
            grouped[_entry_key(entry)].append(entry)
    output_rows: list[dict[str, Any]] = []
    for index, row in enumerate(selected, 1):
        paired = str(row.get("paired_variant_id") or str(row.get("variant_id", "")).removeprefix("clean:"))
        _need(paired in by_variant, f"variant missing from source manifest: {paired}")
        entry = by_variant[paired]
        trace_dir = trace_root / Path(str(row.get("diagnostic_dir", paired))).name
        trace_path = trace_dir / "trace.jsonl"
        _need(trace_path.is_file(), f"trace missing: {trace_path}")
        schedule = [] if str(row.get("condition")) != "perturbed" else grouped[_entry_key(entry)]
        output_rows.append(check_row(row=row, entry=entry, schedule_entries=schedule, trace_path=trace_path, libero_root=libero_root, imports=imports))
        print(f"[{index}/{len(selected)}] {paired} strict={output_rows[-1]['score'].get('strict')} strict20={output_rows[-1]['score'].get('strict20')} terminal_exact={output_rows[-1]['terminal_state_exact']}", flush=True)
    semantics = [row["semantics"] for row in output_rows]
    scores = [row["score"] for row in output_rows]
    score_states = {key: {str(value): sum(1 for score in scores if score.get(key) == value) for value in {score.get(key) for score in scores}} for key in ("strict", "strict20", "relaxed", "weak")}
    return {
        "protocol": PROTOCOL,
        "experiment": EXPERIMENT,
        "source_results": str(results_path),
        "source_results_sha256": file_digest(results_path),
        "source_manifest": str(source_manifest_path),
        "source_manifest_sha256": file_digest(source_manifest_path),
        "trace_root": str(trace_root),
        "rows": output_rows,
        "denominator": len(output_rows),
        "execution_valid_rows": len(output_rows),
        "terminal_state_exact_rows": sum(bool(row["terminal_state_exact"]) for row in output_rows),
        "score_state_counts": score_states,
        "semantics_manifest_sha256": digest(semantics),
        "score_boundary": dict(SCORE_BOUNDARY),
        "physical_trials": 0,
        "model_scores": 0,
        "official_score_imported": False,
        "sealed_holdout_touched": False,
        "independent_score_owner": "codex-093 BDDL parser + FourSuiteFingerMonitor",
    }


def validate_output(output: Mapping[str, Any]) -> bool:
    _need(output.get("protocol") == PROTOCOL, "protocol drift")
    _need(output.get("experiment") == EXPERIMENT, "experiment drift")
    _need(output.get("score_boundary") == SCORE_BOUNDARY, "score boundary drift")
    _need(output.get("physical_trials") == 0, "physical trials emitted")
    _need(output.get("model_scores") == 0, "model scores emitted")
    _need(output.get("official_score_imported") is False, "official score imported")
    _need(output.get("sealed_holdout_touched") is False, "sealed holdout touched")
    rows = output.get("rows")
    _need(isinstance(rows, list) and rows, "rows missing")
    for row in rows:
        _need(isinstance(row.get("score"), Mapping), "score missing")
        _need(all(key in row["score"] for key in ("strict", "strict20", "relaxed", "weak")), "diagnostic field missing")
        _need(isinstance(row.get("semantics"), Mapping), "semantics missing")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--trace-root", type=Path, required=True)
    parser.add_argument("--libero-root", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    output = run_check(
        results_path=args.results,
        source_manifest_path=args.source_manifest,
        trace_root=args.trace_root,
        libero_root=args.libero_root,
        limit=args.limit,
    )
    validate_output(output)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "score_free_physical_checker", "rows": output["rows"].__len__(), "out": str(args.out)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
