"""CLI runner for VLA-Diag v2.0 Stage 3A Zero-Training Controls (3A-1 ~ 3A-4).

Supports three execution modes:
1. Live LIBERO-MOR rollout on ``5090-12~15`` (enforces Gate 0.1 ``benchmark_distractor_pool=0``,
   suite-matched ``TASK_MAX_STEPS``, sharding across 4 GPUs, and JSONL resume).
2. ``--analyze-jsonl``: Aggregates sharded Stage 3A episode JSONLs into the frozen
   ``artifacts/layer3a_controls.json`` schema + Markdown Table 3 summary.
3. ``--dry-run-synthetic``: Runs a full 40-task x 5-seed synthetic Stage 3A validation
   (no GPU/MuJoCo required) to verify end-to-end statistical pairing, McNemar, bootstrap CI,
   and JSON schema generation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .adapters_extra import ensure_non_interactive_libero_config, load_layer3_policy
from .report_builder import (
    build_layer3a_report,
    format_stage3a_markdown_table,
    write_json_artifact,
)
from .stage3a_controls import (
    Stage3AConfig,
    Stage3APolicyWrapper,
    TASK_MAX_STEPS,
    apply_stage3a_language_control,
    stable_seed,
)
from .stats import aggregate_layer3a_condition


DEFAULT_SUITES: tuple[str, ...] = (
    "libero_spatial",
    "libero_object",
    "libero_goal",
    "libero_10",
)

STAGE3A_PRESETS: dict[str, list[dict[str, Any]]] = {
    "3A-1": [
        {"operator": "distractor_instruction", "variant": "v1_legacy_distractor", "severity": 1},
        {"operator": "distractor_instruction", "variant": "punct_only", "severity": 1},
        {"operator": "distractor_instruction", "variant": "distractor_normalized", "severity": 1},
        {"operator": "distractor_instruction", "variant": "length_matched_filler", "severity": 1},
        {"operator": "distractor_instruction", "variant": "prefix_distractor", "severity": 1},
        {"operator": "distractor_instruction", "variant": "off_topic_chatter", "severity": 1},
        {"operator": "distractor_instruction", "variant": "conflicting_in_scene_goal", "severity": 1},
    ],
    "3A-2": [
        {"operator": "action_delay", "variant": "delay3_h1_naive", "severity": 2, "delay_steps": 3, "replan_horizon": 1, "queue_mode": "naive_fifo"},
        {"operator": "action_delay", "variant": "delay3_h4_naive", "severity": 2, "delay_steps": 3, "replan_horizon": 4, "queue_mode": "naive_fifo"},
        {"operator": "action_delay", "variant": "delay3_h8_naive", "severity": 2, "delay_steps": 3, "replan_horizon": 8, "queue_mode": "naive_fifo"},
        {"operator": "action_delay", "variant": "delay3_h4_drop_stale", "severity": 2, "delay_steps": 3, "replan_horizon": 4, "queue_mode": "drop_stale_head"},
        {"operator": "action_delay", "variant": "delay5_h1_drop_stale", "severity": 3, "delay_steps": 5, "replan_horizon": 1, "queue_mode": "drop_stale_head"},
        {"operator": "action_delay", "variant": "delay5_h4_ensemble", "severity": 3, "delay_steps": 5, "replan_horizon": 4, "queue_mode": "temporal_ensemble"},
    ],
    "3A-3": [
        {"operator": "proprio_dropout_zero", "variant": "p100_zero", "severity": 3, "proprio_drop_prob": 1.0, "proprio_replacement": "zero"},
        {"operator": "proprio_dropout_hold", "variant": "p100_clean_hold", "severity": 3, "proprio_drop_prob": 1.0, "proprio_replacement": "clean_hold"},
        {"operator": "proprio_dropout_zero", "variant": "p100_train_mean", "severity": 3, "proprio_drop_prob": 1.0, "proprio_replacement": "train_mean"},
        {"operator": "proprio_sensor_noise", "variant": "p100_small_noise", "severity": 1, "proprio_drop_prob": 1.0, "proprio_replacement": "small_noise", "proprio_noise_std": 0.01},
        {"operator": "proprio_sensor_noise", "variant": "s1_sensor_noise_8d", "severity": 1, "proprio_drop_prob": 1.0, "proprio_replacement": "sensor_noise_8d"},
    ],
    "3A-4": [
        {"operator": "occlusion", "variant": "s2_dual_view", "severity": 2, "occlusion_view_mode": "dual_view", "occlusion_coverage": 0.20},
        {"operator": "occlusion", "variant": "s2_agentview_only", "severity": 2, "occlusion_view_mode": "agentview_only", "occlusion_coverage": 0.20},
        {"operator": "occlusion", "variant": "s2_wrist_only", "severity": 2, "occlusion_view_mode": "wrist_only", "occlusion_coverage": 0.20},
    ],
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(paths: Sequence[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in paths:
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s:
                    rows.append(json.loads(s))
    return rows


def load_model_io_contracts(contracts_path: str | Path | None) -> dict[str, dict[str, bool]]:
    """Load per-model modality consumption flags (``uses_proprio``, ``uses_language``) from Gate 0.3 contracts."""
    if not contracts_path:
        return {}
    p = Path(contracts_path)
    if not p.is_file():
        return {}
    payload = json.loads(p.read_text(encoding="utf-8"))
    models_raw = payload.get("models", {})
    if not isinstance(models_raw, Mapping):
        return {}
    out: dict[str, dict[str, bool]] = {}
    for mid, spec in models_raw.items():
        if not isinstance(spec, Mapping):
            continue
        flags = {
            "uses_proprio": bool(spec.get("uses_proprio", True)),
            "uses_language": bool(spec.get("uses_language", True)),
        }
        aliases = {
            str(mid).strip().lower(),
            str(spec.get("model_id", "")).strip().lower(),
            str(spec.get("display_name", "")).strip().lower(),
        }
        for a in aliases:
            if a:
                out[a] = flags
                out[a.replace("-", "_")] = flags
                out[a.replace("_", "-")] = flags
    return out


def is_non_consuming_operator(
    model_name: str,
    operator: str,
    contracts: Mapping[str, Mapping[str, bool]] | None,
) -> bool:
    """Return True when ``(model_name, operator)`` is a Gate 0.3 Non-Consuming (``NC``) pair."""
    if not contracts:
        return False
    m_low = str(model_name).strip().lower()
    flags = contracts.get(m_low) or contracts.get(m_low.replace("-", "_"))
    if flags is None:
        # Match checkpoint-suffixed variants such as "INTACT-zero-clean" or "intact_zero_c2a_clean_60k".
        m_norm = m_low.replace("-", "_")
        for alias, spec in contracts.items():
            a_norm = alias.replace("-", "_")
            if len(a_norm) >= 4 and (m_norm.startswith(a_norm + "_") or m_norm.startswith(a_norm + " ")):
                flags = spec
                break
    if not flags:
        return False
    op = str(operator).strip().lower()
    if op.startswith("proprio_") and not flags.get("uses_proprio", True):
        return True
    if op == "distractor_instruction" and not flags.get("uses_language", True):
        return True
    return False


def aggregate_jsonl_to_layer3a_report(
    rows: Sequence[Mapping[str, Any]],
    *,
    manifest_sha256: str,
    gate01_verified: bool = True,
    n_bootstrap: int = 10_000,
    model_io_contracts: Mapping[str, Mapping[str, bool]] | None = None,
) -> dict[str, Any]:
    """Aggregate raw Stage 3A episode JSONL rows into ``artifacts/layer3a_controls.json``."""
    by_model_clean: dict[str, list[Mapping[str, Any]]] = {}
    by_group: dict[tuple[str, str, str, str, str], list[Mapping[str, Any]]] = {}

    for r in rows:
        model = str(r["model"])
        if str(r.get("variant")) == "clean" or str(r.get("condition")) == "clean":
            by_model_clean.setdefault(model, []).append(r)
        else:
            key = (
                model,
                str(r["operator"]),
                f"S{r['severity']}" if not str(r["severity"]).startswith("S") else str(r["severity"]),
                str(r["control_id"]),
                str(r["variant"]),
            )
            by_group.setdefault(key, []).append(r)

    # Identify baseline perturbed condition per (model, control_id)
    base_variant_by_control = {
        "3A-1": "v1_legacy_distractor",
        "3A-2": "delay3_h8_naive",
        "3A-3": "p100_zero",
        "3A-4": "s2_dual_view",
    }
    by_control_variant: dict[tuple[str, str, str], list[Mapping[str, Any]]] = {}
    for (m, _op, _sev, c_id, var), g_rows in by_group.items():
        by_control_variant.setdefault((m, c_id, var), []).extend(g_rows)

    records: list[dict[str, Any]] = []
    for (model, op, sev, ctrl_id, variant), fixed_rows in sorted(by_group.items()):
        clean_rows = by_model_clean.get(model, [])
        if not clean_rows:
            continue
        base_var = base_variant_by_control.get(ctrl_id)
        base_rows = by_group.get((model, op, sev, ctrl_id, base_var or ""))
        if not base_rows and base_var:
            base_rows = by_control_variant.get((model, ctrl_id, base_var))
        if not base_rows:
            base_rows = fixed_rows
        is_nc = is_non_consuming_operator(model, op, model_io_contracts)
        agg = aggregate_layer3a_condition(
            clean_rows,
            base_rows,
            fixed_rows,
            n_bootstrap=n_bootstrap,
            seed=0,
            non_consuming=is_nc,
        )
        n_seeds = len({int(r.get("seed_index", r.get("seed", 0))) for r in fixed_rows})
        trunc_flags = [
            bool(r.get("auxiliary_audit", {}).get("truncated", False))
            for r in fixed_rows
            if isinstance(r.get("auxiliary_audit"), Mapping)
        ]
        tok_max = next(
            (
                r["auxiliary_audit"].get("tokenizer_max_length")
                for r in fixed_rows
                if isinstance(r.get("auxiliary_audit"), Mapping)
                and r["auxiliary_audit"].get("tokenizer_max_length") is not None
            ),
            None,
        )
        records.append(
            {
                "model": model,
                "operator": op,
                "severity": sev,
                "control_id": ctrl_id,
                "variant": variant,
                "n_tasks": agg["n_tasks"],
                "n_seeds": n_seeds,
                "sr_clean": agg["sr_clean"],
                "sr_pert_base": agg["sr_pert_base"],
                "sr_3a_fixed": agg["sr_3a_fixed"],
                "r_eng": agg["r_eng"],
                "r_eng_ci95": agg["r_eng_ci95"],
                "mcnemar_p": agg["mcnemar_p"],
                "auxiliary_audit": {
                    "tokenizer_max_length": tok_max,
                    "truncated_episode_frac": float(np.mean(trunc_flags)) if trunc_flags else 0.0,
                },
                "verdict_3a": agg["verdict_3a"],
                "pass_to_3b": agg["pass_to_3b"],
            }
        )

    return build_layer3a_report(
        records,
        manifest_v2_sha256=manifest_sha256,
        gate01_verified=gate01_verified,
    )


def run_synthetic_stage3a_demo(output_json: Path, *, n_bootstrap: int = 2000) -> dict[str, Any]:
    """Run an offline 40-task x 5-seed synthetic Stage 3A simulation to validate the full stack."""
    rng = np.random.default_rng(42)
    rows: list[dict[str, Any]] = []
    sample_instr = "pick up the black bowl between the plate and the ramekin and place it on the plate"

    # Simulated ground-truth success probabilities mirroring paper hypotheses:
    # - OpenVLA-OFT collapses on v1 `.?` & `punct_only`, recovers sharply on `distractor_normalized` (Type A!)
    # - SmolVLA truncates at 48 tokens on long filler
    sim_profiles = [
        ("OpenVLA-OFT", 256, {
            "clean": 0.92,
            "v1_legacy_distractor": 0.02,
            "punct_only": 0.03,
            "distractor_normalized": 0.84,
            "length_matched_filler": 0.86,
            "prefix_distractor": 0.78,
            "off_topic_chatter": 0.85,
            "conflicting_in_scene_goal": 0.62,
        }),
        ("SmolVLA", 48, {
            "clean": 0.88,
            "v1_legacy_distractor": 0.35,
            "punct_only": 0.87,
            "distractor_normalized": 0.40,
            "length_matched_filler": 0.42,
            "prefix_distractor": 0.12,
            "off_topic_chatter": 0.41,
            "conflicting_in_scene_goal": 0.38,
        }),
    ]

    for model, tok_max, probs in sim_profiles:
        for suite in DEFAULT_SUITES:
            for task_id in range(10):
                for seed_idx in range(5):
                    for variant, p_succ in probs.items():
                        _, meta = apply_stage3a_language_control(
                            sample_instr,
                            "clean" if variant == "clean" else variant,
                            severity=1,
                            seed=stable_seed(suite, task_id, seed_idx),
                            tokenizer_max_length=tok_max,
                        )
                        rows.append(
                            {
                                "model": model,
                                "suite": suite,
                                "task_id": task_id,
                                "seed_index": seed_idx,
                                "condition": "clean" if variant == "clean" else "stage3a",
                                "operator": "distractor_instruction",
                                "severity": "S1",
                                "control_id": "3A-1",
                                "variant": variant,
                                "success": bool(rng.random() < p_succ),
                                "auxiliary_audit": meta,
                            }
                        )

    report = aggregate_jsonl_to_layer3a_report(
        rows,
        manifest_sha256="synthetic-dry-run-manifest-v2",
        gate01_verified=True,
        n_bootstrap=n_bootstrap,
    )
    write_json_artifact(report, output_json)
    return report


def build_libero_policy_kwargs(
    policy: str,
    *,
    checkpoint: str | None = None,
    suites: Sequence[str] = (),
    policy_kwargs_json: str | None = None,
    policy_target: str | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    """Build exact ``create_policy`` kwargs matching ``LIBERO-MOR/scripts/evaluate_vla.py``."""
    kwargs: dict[str, Any] = json.loads(policy_kwargs_json) if policy_kwargs_json else {}
    policy_key = str(policy).lower()
    if policy_key == "random":
        kwargs.setdefault("seed", int(seed))
    if checkpoint:
        checkpoint_key = (
            "checkpoint_path"
            if policy_key
            in {
                "external",
                "checkpoint",
                "openpi",
                "pi0",
                "pi05",
                "pi0_libero",
                "pi05_libero",
                "pi0_fast",
                "pi0-fast",
                "intact_zero",
                "intact_zero_probe",
            }
            or ":" in str(policy)
            else "model_path"
        )
        kwargs.setdefault(checkpoint_key, str(checkpoint))
    if policy_target:
        kwargs.setdefault("target", str(policy_target))
    uniq_suites = list(dict.fromkeys(str(s) for s in suites))
    if len(uniq_suites) != 1 and policy_key in {"openvla_oft", "oft"}:
        raise ValueError(
            "OpenVLA-OFT requires exactly one --suites entry per run so its action unnorm_key is unambiguous."
        )
    if len(uniq_suites) == 1 and policy_key in {
        "openvla",
        "openvla_generic",
        "openvla_oft",
        "oft",
        "openpi",
        "pi0",
        "pi05",
        "pi0_libero",
        "pi05_libero",
        "pi0_fast",
        "pi0-fast",
        "groot",
        "groot_n1",
        "groot-n1",
        "gr00t_n1",
        "gr00t-n1",
    }:
        kwargs.setdefault("suite", uniq_suites[0])
    return kwargs


def run_live_libero_stage3a(args: argparse.Namespace) -> None:
    """Execute live Stage 3A controls against a LIBERO-MOR installation on 5090-12~15."""
    if args.libero_repo:
        ensure_non_interactive_libero_config(args.libero_repo, assets_dir=args.assets_dir)
        sys.path.insert(0, str(Path(args.libero_repo).resolve()))
    try:
        from libero.libero import benchmark as libero_benchmark  # type: ignore
        from libero.libero.benchmark.vla_adapters import make_vla_observation  # type: ignore
        from libero.libero.envs import OffScreenRenderEnv  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "LIBERO-MOR runtime not found in PYTHONPATH. Pass --libero-repo /path/to/LIBERO-MOR "
            "on 5090-12~15, or run --dry-run-synthetic / --analyze-jsonl offline."
        ) from exc

    policy = load_layer3_policy(
        args.policy,
        checkpoint=args.checkpoint,
        suites=args.suites,
        policy_kwargs_json=args.policy_kwargs,
        policy_target=args.policy_target,
        build_kwargs_fn=build_libero_policy_kwargs,
    )
    policy_name = args.policy_name or getattr(policy, "name", args.policy)
    eff_tok_max = (
        args.tokenizer_max_length
        if args.tokenizer_max_length is not None
        else getattr(policy, "tokenizer_max_length", None)
    )

    control_ids = list(STAGE3A_PRESETS.keys()) if args.control == "all" else [args.control]
    variants_to_run: list[dict[str, Any]] = [{"control_id": "clean", "operator": "clean", "variant": "clean", "severity": 0}]
    for cid in control_ids:
        for spec in STAGE3A_PRESETS[cid]:
            item = dict(spec)
            item["control_id"] = cid
            variants_to_run.append(item)
    if args.variants:
        allow = set(args.variants)
        variants_to_run = [v for v in variants_to_run if v["variant"] in allow]

    bench_dict = libero_benchmark.get_benchmark_dict()
    work_units: list[tuple[str, int, int, dict[str, Any]]] = []
    for suite in args.suites:
        b = bench_dict[suite]()
        n_tasks = min(b.n_tasks, args.max_tasks_per_suite) if args.max_tasks_per_suite > 0 else b.n_tasks
        for task_id in range(n_tasks):
            for seed_idx in range(args.n_seeds):
                for vspec in variants_to_run:
                    work_units.append((suite, task_id, seed_idx, vspec))

    # Deterministic sharding across 5090-12~15
    shard_units = [u for i, u in enumerate(work_units) if i % args.num_shards == args.shard_index]
    out_jsonl = Path(args.output_jsonl).resolve()
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    completed: set[tuple[str, int, int, str, str]] = set()
    if args.resume and out_jsonl.exists():
        for row in load_jsonl([out_jsonl]):
            completed.add((str(row["suite"]), int(row["task_id"]), int(row["seed_index"]), str(row["control_id"]), str(row["variant"])))

    manifest_sha = (
        str(args.manifest_sha256)
        if getattr(args, "manifest_sha256", None)
        else (sha256_file(Path(args.manifest)) if args.manifest and Path(args.manifest).exists() else "unpinned")
    )

    with out_jsonl.open("a", encoding="utf-8") as log:
        env_cache: dict[tuple[str, int], tuple[Any, Any, str, str | None]] = {}
        try:
            for suite, task_id, seed_idx, vspec in shard_units:
                ukey = (suite, task_id, seed_idx, str(vspec["control_id"]), str(vspec["variant"]))
                if ukey in completed:
                    continue
                if (suite, task_id) not in env_cache:
                    # Close previous env to keep GPU EGL memory bounded on 5090.
                    for old_env, _, _, _ in env_cache.values():
                        old_env.close()
                    env_cache.clear()
                    b = bench_dict[suite]()
                    task = b.get_task(task_id)
                    bddl = b.get_task_bddl_file_path(task_id)
                    init_states = b.get_task_init_states(task_id)
                    # Gate 0.1 HARD ENFORCEMENT: benchmark_distractor_pool=0!
                    env = OffScreenRenderEnv(
                        bddl_file_name=bddl,
                        camera_heights=args.camera_height,
                        camera_widths=args.camera_width,
                        render_gpu_device_id=args.render_gpu_device_id,
                        hard_reset=False,
                        benchmark_distractor_pool=0,
                    )
                    env_cache[(suite, task_id)] = (env, init_states, task.language, getattr(task, "name", None))

                env, init_states, task_lang, task_name = env_cache[(suite, task_id)]
                ep_seed = stable_seed(suite, task_id, seed_idx)
                env.seed(ep_seed)
                env.reset()
                obs = env.set_init_state(init_states[seed_idx % len(init_states)])

                if hasattr(policy, "set_episode_context"):
                    policy.set_episode_context(
                        suite=suite,
                        task_id=task_id,
                        task_name=task_name,
                        language_instruction=task_lang,
                    )

                if vspec["variant"] == "clean":
                    runner_policy: Any = policy
                    runner_policy.reset()
                else:
                    cfg = Stage3AConfig(
                        control_id=str(vspec["control_id"]),
                        variant=str(vspec["variant"]),
                        severity=int(vspec.get("severity", 1)),
                        seed=ep_seed,
                        tokenizer_max_length=eff_tok_max,
                        delay_steps=int(vspec.get("delay_steps", 0)),
                        replan_horizon=vspec.get("replan_horizon"),
                        queue_mode=str(vspec.get("queue_mode", "naive_fifo")),
                        proprio_drop_prob=float(vspec.get("proprio_drop_prob", 0.0)),
                        proprio_replacement=str(vspec.get("proprio_replacement", "clean_hold")),
                        proprio_noise_std=float(vspec.get("proprio_noise_std", 0.01)),
                        occlusion_view_mode=str(vspec.get("occlusion_view_mode", "dual_view")),
                        occlusion_coverage=float(vspec.get("occlusion_coverage", 0.0)),
                    )
                    runner_policy = Stage3APolicyWrapper(policy, cfg)
                    runner_policy.reset(episode_seed=ep_seed)

                # Wait steps (matches Layer 0 Gate 0.1 protocol: set_wait_phase + on_wait_complete)
                if hasattr(env, "set_wait_phase"):
                    env.set_wait_phase(True)
                dummy = np.zeros(7, dtype=np.float32)
                dummy[-1] = -1.0
                for _ in range(args.num_steps_wait):
                    obs, _, _, _ = env.step(dummy)
                if hasattr(env, "set_wait_phase"):
                    env.set_wait_phase(False)
                if hasattr(runner_policy, "on_wait_complete"):
                    runner_policy.on_wait_complete(obs)

                max_steps = args.max_steps if args.max_steps > 0 else TASK_MAX_STEPS[suite]
                success = False
                steps = 0
                for steps in range(1, max_steps + 1):
                    vla_obs = make_vla_observation(obs, language=task_lang)
                    action = runner_policy.predict(vla_obs)
                    obs, _, done, _ = env.step(action)
                    if bool(env.check_success()):
                        success = True
                        break
                    if done:
                        break

                # Forward standardized Layer 3 adapter telemetry (eval-v2 Sec. 7) if exposed.
                adapter_diag: dict[str, Any] = {}
                raw_diag = getattr(policy, "last_diagnostics", None)
                if isinstance(raw_diag, Mapping):
                    for tk in (
                        "tokenizer_max_length",
                        "prompt_token_len",
                        "tokenizer_truncated",
                        "replan_horizon",
                        "norm_stats_ref",
                    ):
                        if tk in raw_diag:
                            adapter_diag[tk] = raw_diag[tk]

                aux_audit = dict(getattr(runner_policy, "last_metadata", {}))
                if adapter_diag:
                    aux_audit["adapter_diagnostics"] = adapter_diag
                    if aux_audit.get("tokenizer_max_length") is None and "tokenizer_max_length" in adapter_diag:
                        aux_audit["tokenizer_max_length"] = adapter_diag["tokenizer_max_length"]
                    if "tokenizer_truncated" in adapter_diag and not aux_audit.get("truncated"):
                        aux_audit["truncated"] = bool(adapter_diag["tokenizer_truncated"])

                row = {
                    "model": policy_name,
                    "suite": suite,
                    "task_id": task_id,
                    "seed_index": seed_idx,
                    "condition": "clean" if vspec["variant"] == "clean" else "stage3a",
                    "operator": str(vspec["operator"]),
                    "severity": f"S{vspec['severity']}",
                    "control_id": str(vspec["control_id"]),
                    "variant": str(vspec["variant"]),
                    "success": success,
                    "episode_length": steps,
                    "camera_height": int(args.camera_height),
                    "camera_width": int(args.camera_width),
                    "manifest_v2_sha256": manifest_sha,
                    "gate01_distractor_pool": 0,
                    "auxiliary_audit": aux_audit,
                }
                log.write(json.dumps(row, sort_keys=True) + "\n")
                log.flush()
        finally:
            for old_env, _, _, _ in env_cache.values():
                old_env.close()
            policy.close()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="VLA-Diag v2.0 Stage 3A Zero-Training Control Runner")
    p.add_argument("--dry-run-synthetic", action="store_true", help="Run offline synthetic 40-task demo")
    p.add_argument("--analyze-jsonl", nargs="+", type=Path, help="Aggregate JSONL files into layer3a_controls.json")
    p.add_argument("--output-json", type=Path, default=Path("artifacts/layer3a_controls.json"))
    p.add_argument("--output-jsonl", type=Path, default=Path("artifacts/stage3a_episodes.jsonl"))
    p.add_argument("--libero-repo", type=str, default=None)
    p.add_argument("--assets-dir", type=str, default=None, help="Override LIBERO MuJoCo assets directory")
    p.add_argument("--manifest", type=str, default=None)
    p.add_argument("--manifest-sha256", type=str, default=None, help="Explicit frozen Manifest v2 SHA-256 override")
    p.add_argument("--model-io-contracts", type=str, default=None, help="Path to artifacts/model_io_contracts.json for Gate 0.3 NC verdicts")
    p.add_argument("--policy", type=str, default="openvla_oft")
    p.add_argument("--policy-name", type=str, default=None)
    p.add_argument("--checkpoint", type=str, default=None)
    p.add_argument("--policy-kwargs", type=str, default=None, help="JSON dict forwarded to create_policy")
    p.add_argument("--policy-target", type=str, default=None, help="module:factory for external policy")
    p.add_argument("--control", choices=["3A-1", "3A-2", "3A-3", "3A-4", "all"], default="3A-1")
    p.add_argument("--variants", nargs="+", default=None, help="Optional subset of variant names (include 'clean' if desired)")
    p.add_argument("--suites", nargs="+", default=list(DEFAULT_SUITES))
    p.add_argument("--max-tasks-per-suite", type=int, default=0, help="0 uses all tasks in suite")
    p.add_argument("--n-seeds", type=int, default=5)
    p.add_argument("--max-steps", type=int, default=0, help="0 uses suite-matched TASK_MAX_STEPS")
    p.add_argument("--num-steps-wait", type=int, default=10)
    p.add_argument("--camera-height", type=int, default=256)
    p.add_argument("--camera-width", type=int, default=256)
    p.add_argument("--render-gpu-device-id", type=int, default=0)
    p.add_argument("--tokenizer-max-length", type=int, default=None)
    p.add_argument("--shard-index", type=int, default=0)
    p.add_argument("--num-shards", type=int, default=1)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--n-bootstrap", type=int, default=10_000)
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.dry_run_synthetic:
        report = run_synthetic_stage3a_demo(args.output_json, n_bootstrap=min(2000, args.n_bootstrap))
        print(format_stage3a_markdown_table(report))
        print(f"Wrote synthetic Stage 3A report -> {args.output_json}")
        return 0
    if args.analyze_jsonl:
        rows = load_jsonl(args.analyze_jsonl)
        manifest_sha = (
            str(args.manifest_sha256)
            if getattr(args, "manifest_sha256", None)
            else (sha256_file(Path(args.manifest)) if args.manifest and Path(args.manifest).exists() else "unpinned")
        )
        contracts_path = args.model_io_contracts or (
            "artifacts/model_io_contracts.json" if Path("artifacts/model_io_contracts.json").is_file() else None
        )
        contracts = load_model_io_contracts(contracts_path)
        report = aggregate_jsonl_to_layer3a_report(
            rows,
            manifest_sha256=manifest_sha,
            gate01_verified=True,
            n_bootstrap=args.n_bootstrap,
            model_io_contracts=contracts,
        )
        write_json_artifact(report, args.output_json)
        print(format_stage3a_markdown_table(report))
        print(f"Wrote Stage 3A report -> {args.output_json}")
        return 0

    run_live_libero_stage3a(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
