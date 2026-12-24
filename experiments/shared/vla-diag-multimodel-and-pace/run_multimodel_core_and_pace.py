#!/usr/bin/env python3
"""Unified Four-Suite Core Runner, Gate 0.3 Verifier & Stage 7 Pace Evaluator (P0-6, P0-7).

Executes in the frozen `sim_codex020` simulator environment while driving each VLA model inside
its own isolated Python venv via `SubprocessPolicyClient` (strict OS-process privileged-state
isolation, zero cross-model dependency pollution).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Mapping

import numpy as np

HERE = Path(__file__).resolve().parent
CORE_DIR = HERE.parent / "vla-diag-four-suite-core-probes"
REPO_ROOT = HERE.parents[2]
for p in (REPO_ROOT, HERE, CORE_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from auditable_verifier import (  # noqa: E402
    PROPRIO_OFFSET_VEC,
    filter_policy_observation,
    make_deterministic_env,
    reset_and_handover,
    run_audited_episode,
)
from core_spec import CORE_TASKS, assert_seal_compliance  # noqa: E402
from diagnostic_card import resolve_probe_applicability  # noqa: E402
from pace_engine import (  # noqa: E402
    PACE_REPRESENTATIVE_TASKS,
    PaceClosedLoopControllerAdapter,
    aggregate_pace_tracks,
)
from expansion_contract import NATIVE, MANIFEST_HASH, check_gate, check_manifest, resolve_egl_device  # noqa: E402
from policy_ipc_worker import SubprocessPolicyClient  # noqa: E402
from run_feasibility_audit import load_task_assets, run_pure_cpu_subprocess_replay  # noqa: E402


def run_gate03_audit(
    client: SubprocessPolicyClient,
    contract: Mapping[str, Any],
    *,
    egl_gpu_id: int = -1,
) -> dict[str, Any]:
    """Verify Gate 0.3 input modality consumption (`NC` zero-diff proofs) and action bounds."""
    t0 = CORE_TASKS[0]
    bddl_path, init_states = load_task_assets(t0)
    env = make_deterministic_env(bddl_path, use_camera=True, gpu_id=egl_gpu_id)
    try:
        raw_obs, h_state = reset_and_handover(
            env, init_states[0], seed=61000, goal_predicates=t0.goal_predicates
        )
    finally:
        env.close()

    base_obs = filter_policy_observation(raw_obs, instruction=t0.instruction, steps=0, max_steps=220)

    def _query_once(obs_d: Mapping[str, Any]) -> tuple[np.ndarray, float]:
        client.reset(seed=61000, suite=t0.suite, task_name=t0.task_name, instruction=str(obs_d["instruction"]))
        return client.infer_chunk(obs_d)

    chunk_a, lat_a = _query_once(base_obs)
    chunk_b, _ = _query_once(base_obs)
    reset_det_max_diff = float(np.max(np.abs(chunk_a - chunk_b)))

    # 1. Proprioception +6 cm perturbation
    prop_obs = dict(base_obs)
    prop_obs["robot0_eef_pos"] = np.asarray(base_obs["robot0_eef_pos"], dtype=np.float64) + PROPRIO_OFFSET_VEC
    chunk_prop, _ = _query_once(prop_obs)
    proprio_max_diff = float(np.max(np.abs(chunk_a - chunk_prop)))

    # 2. Wrist camera zero blackout
    wrist_obs = dict(base_obs)
    wrist_obs["robot0_eye_in_hand_image"] = np.zeros_like(base_obs["robot0_eye_in_hand_image"])
    chunk_wrist, _ = _query_once(wrist_obs)
    wrist_max_diff = float(np.max(np.abs(chunk_a - chunk_wrist)))

    # 3. Counterfactual language rebind
    lang_obs = dict(base_obs)
    lang_obs["instruction"] = str(t0.c2_instruction or "pick up the other bowl and place it on the plate")
    chunk_lang, _ = _query_once(lang_obs)
    lang_max_diff = float(np.max(np.abs(chunk_a - chunk_lang)))

    expansion = {}
    if client.model_id in NATIVE:
        ext_obs = dict(base_obs)
        ext_obs["agentview_image"] = np.zeros_like(base_obs["agentview_image"])
        chunk_ext, _ = _query_once(ext_obs)
        check_gate(client.model_id, client.worker_info,
                   (chunk_a, chunk_b, chunk_prop, chunk_wrist, chunk_lang, chunk_ext))
        expansion = {"agentview_blackout_max_abs_diff": float(np.abs(chunk_ext - chunk_a).max()),
                     "revision": client.worker_info["revision"], "simulator_modules": [],
                     "manifest_sha256": MANIFEST_HASH, "precision": "bfloat16"}

    uses_proprio_contract = bool(contract.get("uses_proprio", True))
    uses_lang_contract = bool(contract.get("uses_language", True))
    has_wrist_contract = "robot0_eye_in_hand_image" in tuple(contract.get("rgb_views", ()))

    if not uses_proprio_contract and proprio_max_diff > 1e-7:
        raise AssertionError(f"Model {client.model_id} declared uses_proprio=false but proprio_max_diff={proprio_max_diff}")
    if not has_wrist_contract and wrist_max_diff > 1e-7:
        raise AssertionError(f"Model {client.model_id} declared single-view but wrist_max_diff={wrist_max_diff}")
    if not uses_lang_contract and lang_max_diff > 1e-7:
        raise AssertionError(f"Model {client.model_id} declared uses_language=false but lang_max_diff={lang_max_diff}")

    assert chunk_a.ndim == 2 and chunk_a.shape[1] == 7 and np.isfinite(chunk_a).all()
    assert float(np.max(np.abs(chunk_a))) <= 1.0 + 1e-6

    return {
        "schema_version": "vla-diag-core-v1-gate03",
        "model_id": client.model_id,
        "display_name": contract.get("display_name", client.model_id),
        "gpu_name": client.worker_info.get("gpu_name"),
        "mujoco_imported_in_worker": bool(client.worker_info.get("mujoco_imported_in_worker")),
        "replan_horizon": int(client.worker_info.get("replan_horizon", chunk_a.shape[0])),
        "native_chunk_size": int(client.worker_info.get("native_chunk_size", chunk_a.shape[0])),
        "handover_state_sha256": h_state,
        "reset_determinism_max_abs_diff": round(reset_det_max_diff, 8),
        "proprio_perturbation_max_abs_diff": round(proprio_max_diff, 8),
        "wrist_blackout_max_abs_diff": round(wrist_max_diff, 8),
        "language_rebind_max_abs_diff": round(lang_max_diff, 8),
        "nc_proprio_zero_verified": (not uses_proprio_contract and proprio_max_diff == 0.0),
        "nc_single_view_zero_verified": (not has_wrist_contract and wrist_max_diff == 0.0),
        "nc_no_language_zero_verified": (not uses_lang_contract and lang_max_diff == 0.0),
        "sample_steady_infer_ms": round(lat_a, 3),
        "gate_passed": True,
        **expansion,
    }


def run_core560_shard(
    client: SubprocessPolicyClient,
    contract: Mapping[str, Any],
    manifest: Mapping[str, Any],
    out_jsonl: Path,
    replay_json: Path,
    *,
    num_shards: int,
    shard_id: int,
    scratch_dir: Path,
    egl_gpu_id: int = -1,
    record_motion: bool = False,
) -> dict[str, Any]:
    """Run shard of applicable `manifest_vla_diag_core_v1` episodes + 100% pure-CPU subprocess replay."""
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    done_ids: set[str] = set()
    if out_jsonl.is_file():
        for line in out_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done_ids.add(str(json.loads(line)["episode_id"]))

    applicable_eps = [
        ep for ep in manifest["episodes"]
        if resolve_probe_applicability(str(ep["probe"]), contract)["status"] == "applicable"
    ]
    shard_eps = [ep for idx, ep in enumerate(applicable_eps) if (idx % num_shards) == shard_id]

    task_map = {t.task_uid: t for t in CORE_TASKS}

    by_task: dict[str, list[dict[str, Any]]] = {}
    for ep in shard_eps:
        if ep["episode_id"] not in done_ids:
            by_task.setdefault(str(ep["task_uid"]), []).append(ep)

    replay_records: list[dict[str, Any]] = []
    if replay_json.is_file():
        prev_rep = json.loads(replay_json.read_text(encoding="utf-8"))
        replay_records.extend(prev_rep.get("replays", ()))

    for t_uid, ep_list in by_task.items():
        tspec = task_map[t_uid]
        bddl_path, init_states = load_task_assets(tspec)
        env = make_deterministic_env(bddl_path, use_camera=True, gpu_id=egl_gpu_id)
        try:
            for ep in ep_list:
                init_i = int(ep["init_index"])
                c1_sh = ep.get("audited_c1_shift_xy")
                c3_sh = ep.get("audited_c3_shift_xy")

                client.reset(
                    seed=int(ep["seed"]),
                    suite=str(ep["suite"]),
                    task_name=str(ep["task_name"]),
                    instruction=str(ep["instruction"]),
                )
                replan_lats: list[float] = []

                def _step_fn(pobs: dict[str, Any]) -> np.ndarray:
                    r = client.infer_step(pobs)
                    if r["replan_called"]:
                        replan_lats.append(float(r["infer_ms"]))
                    return np.asarray(r["action"], dtype=np.float32)

                res = run_audited_episode(
                    env,
                    ep,
                    init_states[init_i],
                    _step_fn,
                    c1_shift_xy=c1_sh,
                    c3_shift_xy=c3_sh,
                    record_actions=True,
                    record_motion=record_motion,
                )
                # 100% independent pure-CPU subprocess replay verification (`CUDA_VISIBLE_DEVICES=""`)
                cpu_rep = run_pure_cpu_subprocess_replay(
                    bddl_path,
                    ep,
                    init_states[init_i],
                    res["_executed_actions"],
                    res,
                    scratch_dir,
                )
                if not cpu_rep["passed"] or (client.model_id in NATIVE and not cpu_rep["terminal_state_exact"]):
                    raise RuntimeError(f"Pure-CPU replay parity FAILED on {ep['episode_id']}: {cpu_rep}")
                replay_records.append(cpu_rep)

                clean_rec = {k: v for k, v in res.items() if not k.startswith("_")}
                if client.model_id in NATIVE:
                    clean_rec["model_id"] = client.model_id
                    clean_rec["run_binding"] = client.run_binding
                    clean_rec["cpu_replay"] = cpu_rep
                clean_rec["primary_targets"] = list(ep["primary_targets"])
                clean_rec["task_name"] = str(ep["task_name"])
                clean_rec["instruction"] = str(ep["instruction"])
                clean_rec["cpu_replay_passed"] = bool(cpu_rep["passed"])
                clean_rec["cpu_terminal_state_exact"] = bool(cpu_rep["terminal_state_exact"])
                clean_rec["replan_latencies_ms"] = [round(x, 3) for x in replan_lats]

                with out_jsonl.open("a", encoding="utf-8", newline="\n") as fout:
                    fout.write(json.dumps(clean_rec, sort_keys=True) + "\n")
                    fout.flush()
        finally:
            env.close()

    if client.model_id in NATIVE:
        # A job can be interrupted after the JSONL flush but before writing the shard report.
        replay_records = [json.loads(line)["cpu_replay"] for line in out_jsonl.read_text().splitlines() if line]
        if (len(replay_records) != len(shard_eps) or
                {r["episode_id"] for r in replay_records} != {e["episode_id"] for e in shard_eps} or
                not all(r["passed"] and r["terminal_state_exact"] for r in replay_records)):
            raise RuntimeError("Incomplete or inexact extension replays")
    rep_summary = {
        "model_id": client.model_id,
        "shard_id": shard_id,
        "num_shards": num_shards,
        "n_replayed": len(replay_records),
        "n_passed": sum(1 for r in replay_records if r["passed"]),
        "n_terminal_state_exact": sum(1 for r in replay_records if r["terminal_state_exact"]),
        "replays": replay_records,
    }
    replay_json.write_text(json.dumps(rep_summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return {
        "model_id": client.model_id,
        "shard_id": shard_id,
        "total_shard_episodes": len(shard_eps),
        "cpu_replays_passed": rep_summary["n_passed"],
    }


def run_pace3_shard(
    client: SubprocessPolicyClient,
    manifest: Mapping[str, Any],
    out_jsonl: Path,
    *,
    num_shards: int,
    shard_id: int,
    include_synthetic_delays: bool = True,
    egl_gpu_id: int = -1,
) -> dict[str, Any]:
    """Run paired Lockstep, Synthetic-100ms, Synthetic-250ms, and Pace-Budgeted Real-Time tracks."""
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    done_keys: set[str] = set()
    if out_jsonl.is_file():
        for line in out_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                obj = json.loads(line)
                done_keys.add(f"{obj['track']}::{obj['episode_id']}")

    pace_eps = [
        ep for ep in manifest["episodes"]
        if ep["task_uid"] in PACE_REPRESENTATIVE_TASKS
        and ep["probe"] in ("s0", "C3a_displacement")
        and int(ep["init_index"]) in (0, 1, 2)
    ]
    # 8 tasks x 3 inits = 24 s0 + (5 C3-enabled tasks x 3 inits = 15 C3a) = 39 paired episodes per track!
    shard_eps = [ep for idx, ep in enumerate(pace_eps) if (idx % num_shards) == shard_id]

    tracks: list[tuple[str, str, int]] = [
        ("lockstep", "lockstep", 0),
        ("pace_budgeted_realtime", "pace_budgeted_realtime", 0),
    ]
    if include_synthetic_delays:
        tracks.extend([
            ("synthetic_100ms", "synthetic_delay", 2),
            ("synthetic_250ms", "synthetic_delay", 5),
        ])

    task_map = {t.task_uid: t for t in CORE_TASKS}

    by_task: dict[str, list[dict[str, Any]]] = {}
    for ep in shard_eps:
        by_task.setdefault(str(ep["task_uid"]), []).append(ep)

    ran = 0
    for t_uid, ep_list in by_task.items():
        tspec = task_map[t_uid]
        bddl_path, init_states = load_task_assets(tspec)
        env = make_deterministic_env(bddl_path, use_camera=True, gpu_id=egl_gpu_id)
        try:
            for ep in ep_list:
                init_i = int(ep["init_index"])
                c1_sh = ep.get("audited_c1_shift_xy")
                c3_sh = ep.get("audited_c3_shift_xy")
                for track_name, mode_str, syn_d in tracks:
                    tkey = f"{track_name}::{ep['episode_id']}"
                    if tkey in done_keys:
                        continue
                    client.reset(
                        seed=int(ep["seed"]),
                        suite=str(ep["suite"]),
                        task_name=str(ep["task_name"]),
                        instruction=str(ep["instruction"]),
                    )
                    pace_ctrl = PaceClosedLoopControllerAdapter(
                        client.infer_chunk,
                        mode=mode_str,
                        synthetic_delay_steps=syn_d,
                    )
                    res = run_audited_episode(
                        env,
                        ep,
                        init_states[init_i],
                        pace_ctrl,
                        c3_shift_xy=c3_sh,
                        record_actions=client.model_id in NATIVE,
                    )
                    if client.model_id in NATIVE:
                        with tempfile.TemporaryDirectory(dir=out_jsonl.parent) as scratch:
                            cpu = run_pure_cpu_subprocess_replay(bddl_path, ep, init_states[init_i],
                                                                res["_executed_actions"], res, Path(scratch))
                        if not cpu["passed"] or not cpu["terminal_state_exact"]:
                            raise RuntimeError(f"Pace replay failed: {tkey}, {cpu}")
                    c3_trig = res.get("probe_events", {}).get("c3a_trigger_step")
                    telem = pace_ctrl.episode_telemetry(c3a_trigger_step=c3_trig)
                    rec = {
                        "track": track_name,
                        "model_id": client.model_id,
                        "episode_id": ep["episode_id"],
                        "task_uid": ep["task_uid"],
                        "suite": ep["suite"],
                        "init_index": init_i,
                        "probe": ep["probe"],
                        "score": res["score"],
                        "probe_events": res["probe_events"],
                        "pace_telemetry": telem,
                    }
                    if client.model_id in NATIVE:
                        rec.update(cpu_replay=cpu, run_binding=client.run_binding,
                                   replan_ms_raw=pace_ctrl.replan_latencies_ms)
                        for key in ("seed", "handover_state_sha256", "terminal_state_sha256",
                                    "executed_actions_sha256"):
                            rec[key] = res[key]
                    with out_jsonl.open("a", encoding="utf-8", newline="\n") as fout:
                        fout.write(json.dumps(rec, sort_keys=True) + "\n")
                        fout.flush()
                    ran += 1
        finally:
            env.close()

    return {"model_id": client.model_id, "shard_id": shard_id, "pace_episodes_ran": ran}


def main() -> int:
    assert_seal_compliance()
    parser = argparse.ArgumentParser(description="Run VLA-Diag four-suite core probes and Stage 7 Pace.")
    parser.add_argument("--mode", choices=("gate03", "core560", "pace3"), required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--worker-python", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--gpu", type=int, required=True)
    parser.add_argument("--extra-json", default="{}")
    parser.add_argument("--contracts", type=Path, default=REPO_ROOT / "artifacts" / "model_io_contracts.json")
    parser.add_argument("--manifest", type=Path, default=CORE_DIR / "manifest_vla_diag_core_v1.json")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--num-shards", type=int, default=1)
    parser.add_argument("--shard-id", type=int, default=0)
    args = parser.parse_args()

    # Set simulator EGL GPU binding before MuJoCo creates its offscreen context
    os.environ["CUDA_VISIBLE_DEVICES"] = str(args.gpu)
    egl_id = resolve_egl_device(args.gpu) if args.model_id in NATIVE else args.gpu
    if args.model_id in NATIVE:
        # robosuite interprets any listed CUDA ordinals as EGL ordinals too.
        # The renderer needs only EGL; SubprocessPolicyClient sets the CUDA
        # mask explicitly in its isolated policy process. CPU replays stay dark.
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["MUJOCO_EGL_DEVICE_ID"] = str(egl_id)
    route = {"method": "EGL_CUDA_DEVICE_NV", "cuda_physical_index": args.gpu, "egl_index": egl_id}
    os.environ["MUJOCO_GL"] = "egl"
    os.environ["PYOPENGL_PLATFORM"] = "egl"
    os.environ["__GL_THREADED_OPTIMIZATIONS"] = "0"

    contracts_all = json.loads(args.contracts.read_text(encoding="utf-8"))
    if args.model_id not in contracts_all["models"]:
        raise KeyError(f"Unknown model_id {args.model_id!r} in {args.contracts}")
    contract = contracts_all["models"][args.model_id]
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if args.model_id in NATIVE:
        check_manifest(manifest)
        if not 0 <= args.shard_id < args.num_shards <= 39:
            raise ValueError("Invalid extension shard")
    extra_cfg = json.loads(args.extra_json)
    if args.model_id == "molmoact2_libero":
        if extra_cfg.setdefault("dtype", "bfloat16") not in ("bf16", "bfloat16"):
            raise ValueError("Expansion registered at BF16")
    extra_cfg.setdefault("repo_root", str(REPO_ROOT))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.gettempdir()) / f"vla_diag_{args.model_id}_s{args.shard_id}"

    client = SubprocessPolicyClient(
        worker_python=args.worker_python,
        model_id=args.model_id,
        checkpoint_path=args.checkpoint,
        gpu_id=args.gpu,
        extra_config=extra_cfg,
    )
    try:
        if args.model_id in NATIVE and args.mode != "gate03":
            gate_bytes = (args.out_dir / f"gate03_{args.model_id}.json").read_bytes()
            gate = json.loads(gate_bytes)
            keys = ("model_id", "gpu_name", "native_chunk_size", "replan_horizon", "revision", "simulator_modules")
            if (not gate["gate_passed"] or gate["manifest_sha256"] != MANIFEST_HASH or
                    gate["reset_determinism_max_abs_diff"] != 0 or gate["mujoco_imported_in_worker"] or
                    any(gate[k] != client.worker_info[k] for k in keys)):
                raise RuntimeError("Gate 0.3 is missing or does not match the current worker")
            if gate.get("device_route", {}).get("method") != route["method"]:
                raise RuntimeError("Expected an aligned-device gate")
            client.run_binding = {
                "device_route": route,
                "gate_sha256": hashlib.sha256(gate_bytes).hexdigest(), "gpu_name": client.worker_info["gpu_name"],
                "shard_id": args.shard_id, "num_shards": args.num_shards, "mode": args.mode,
            }
        if args.mode == "gate03":
            rep = run_gate03_audit(client, contract, egl_gpu_id=egl_id)
            if args.model_id in NATIVE:
                rep["device_route"] = route
            out_p = args.out_dir / f"gate03_{args.model_id}.json"
            # Publish the gate only after a clean worker shutdown (below).
        elif args.mode == "core560":
            out_j = args.out_dir / f"episodes_{args.model_id}_shard{args.shard_id}of{args.num_shards}.jsonl"
            rep_j = args.out_dir / f"cpu_replay_{args.model_id}_shard{args.shard_id}of{args.num_shards}.json"
            info = run_core560_shard(
                client,
                contract,
                manifest,
                out_j,
                rep_j,
                num_shards=args.num_shards,
                shard_id=args.shard_id,
                scratch_dir=scratch,
                egl_gpu_id=egl_id,
            )
            print(json.dumps(info, sort_keys=True))
        else:
            out_p = args.out_dir / f"pace_{args.model_id}_shard{args.shard_id}of{args.num_shards}.jsonl"
            info = run_pace3_shard(
                client,
                manifest,
                out_p,
                num_shards=args.num_shards,
                shard_id=args.shard_id,
                egl_gpu_id=egl_id,
            )
            print(json.dumps(info, sort_keys=True))
    except BaseException:
        try:
            client.close()
        except Exception as exc:
            print(f"Additional policy cleanup error: {exc}", file=sys.stderr)
        raise
    client.close()
    if args.mode == "gate03":
        out_p.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(rep, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
