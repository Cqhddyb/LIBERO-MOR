"""CLI runner for VLA-Diag v2.0 Stage 3D-Zero INTACT-Grade White-Box Representation Probes.

Executes Pillars 1–6 from ``LAYER3_ATTRIBUTION_SPEC.md`` Sec. 5:
- ``analyze-cache``: Runs full Pillars 1–4 & 6C offline analytics on a saved ``EpisodeProbeCache``
  ``.npz`` and emits ``artifacts/layer3_attribution_report.json`` conforming to the 4D Card schema.
- ``synthetic-demo``: Generates two contrasting episode-disjoint synthetic caches
  (Case 1: Linear Gauge Shift [Type B/C] vs Case 2: Irreversible Information Loss [Type D]),
  runs all 6 INTACT pillars, and exports a verified ``layer3_attribution_report.json``.
- ``collect-libero``: Attaches ``CutpointHookManager`` (``C1/C2/C3``) to any LIBERO-MOR adapter
  on ``5090-12~15``, collects paired Clean/Perturbed episode-disjoint probe caches, and runs
  zero-backprop 4-channel Condition Shuffle Response ``Delta_sep``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from .adapters_extra import (
    ensure_non_interactive_libero_config,
    load_layer3_policy,
    quat2axisangle,
)
from .hooks_torch import (
    CANONICAL_CUTPOINTS,
    CutpointHookManager,
    EpisodeProbeCache,
    GaugeInjectionHook,
    UnifiedProbeDriver,
    VRAMWatchdog,
    resolve_probe_modules,
)
from .probes_causal_dynamics import (
    evaluate_forward_dynamics_probe,
    run_condition_shuffle_probe,
)
from .probes_geometry import compute_action_alignment, profile_layerwise_collapse
from .probes_ridge_gauge import (
    evaluate_dual_ridge_regression,
    evaluate_dual_task_id_probe,
    fit_gauge_control_maps,
)
from .report_builder import (
    build_attribution_entry,
    build_layer3_attribution_report,
    write_json_artifact,
)
from .run_stage3a import build_libero_policy_kwargs
from .stage3a_controls import (
    Stage3AConfig,
    Stage3APolicyWrapper,
    TASK_MAX_STEPS,
    apply_8d_proprio_sensor_noise,
    stable_seed,
)
from .stats import compute_recovery_ratio


def analyze_probe_cache(
    cache: EpisodeProbeCache,
    *,
    gauge_cutpoint: str = "C1_vision_encoder",
    n_cal_episodes: int = 64,
    gauge_pca_dim: int | None = 128,
    fwd_delta_steps: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Execute INTACT Pillars 1–4 + 6C on a paired Clean/Perturbed ``EpisodeProbeCache``."""
    layer_profile = profile_layerwise_collapse(
        cache.cutpoints_clean,
        cache.cutpoints_pert,
        cutpoint_order=CANONICAL_CUTPOINTS,
        knn_k=15,
    )

    cutpoints_out: dict[str, dict[str, Any]] = {}
    for cp, geom_stats in layer_profile.items():
        zc = np.asarray(cache.cutpoints_clean[cp], dtype=np.float64)
        zp = np.asarray(cache.cutpoints_pert[cp], dtype=np.float64)
        ridge_c2p: dict[str, float | None] = {"action": None, "obj_3d": None, "eef_vis": None, "task_id_acc": None}
        ridge_p2p: dict[str, float | None] = {"action": None, "obj_3d": None, "eef_vis": None, "task_id_acc": None}
        ridge_diag: dict[str, str] = {}

        if cache.expert_actions is not None:
            r_act = evaluate_dual_ridge_regression(zc, zp, cache.expert_actions, cache.episode_ids, seed=seed)
            ridge_c2p["action"] = r_act["clean_to_pert_r2"]
            ridge_p2p["action"] = r_act["pert_to_pert_r2"]
            ridge_diag["action"] = r_act["diagnosis"]

        if cache.gt_target_obj_3d is not None:
            r_obj = evaluate_dual_ridge_regression(zc, zp, cache.gt_target_obj_3d, cache.episode_ids, seed=seed)
            ridge_c2p["obj_3d"] = r_obj["clean_to_pert_r2"]
            ridge_p2p["obj_3d"] = r_obj["pert_to_pert_r2"]
            ridge_diag["obj_3d"] = r_obj["diagnosis"]

        if cache.gt_eef_6d is not None:
            r_eef = evaluate_dual_ridge_regression(zc, zp, cache.gt_eef_6d, cache.episode_ids, seed=seed)
            ridge_c2p["eef_vis"] = r_eef["clean_to_pert_r2"]
            ridge_p2p["eef_vis"] = r_eef["pert_to_pert_r2"]
            ridge_diag["eef_vis"] = r_eef["diagnosis"]

        if np.unique(cache.task_ids).size >= 2:
            r_tid = evaluate_dual_task_id_probe(zc, zp, cache.task_ids, cache.episode_ids, seed=seed)
            ridge_c2p["task_id_acc"] = r_tid["clean_to_pert_acc"]
            ridge_p2p["task_id_acc"] = r_tid["pert_to_pert_acc"]

        entry = dict(geom_stats)
        entry["ridge_clean_to_pert_r2"] = ridge_c2p
        entry["ridge_pert_to_pert_r2"] = ridge_p2p
        entry["ridge_diagnosis"] = ridge_diag
        cutpoints_out[cp] = entry

    # Pillar 4: Clean <-> Perturbed Linear Gauge Control (offline fit + null verification)
    gauge_block: dict[str, Any] = {}
    if gauge_cutpoint in cache.cutpoints_clean and gauge_cutpoint in cache.cutpoints_pert:
        _, _, g_summary = fit_gauge_control_maps(
            cache.cutpoints_pert[gauge_cutpoint],
            cache.cutpoints_clean[gauge_cutpoint],
            cache.episode_ids,
            n_cal_episodes=n_cal_episodes,
            pca_dim=gauge_pca_dim,
            seed=seed,
        )
        gauge_block = {"cutpoint": gauge_cutpoint, **g_summary}

    # Pillar 3 Action-Space Alignment (Predicted vs Expert)
    action_align: dict[str, Any] = {}
    if cache.expert_actions is not None:
        if cache.pred_actions_clean is not None:
            action_align["clean_vs_expert"] = compute_action_alignment(
                cache.pred_actions_clean, cache.expert_actions, knn_k=15
            )
        if cache.pred_actions_pert is not None:
            action_align["pert_vs_expert"] = compute_action_alignment(
                cache.pred_actions_pert, cache.expert_actions, knn_k=15
            )

    # Pillar 6C Forward-Dynamics Probe (t + Delta EEF shift from C3 or C2)
    fwd_probe: dict[str, Any] | None = None
    dyn_cp = "C3_action_head_in" if "C3_action_head_in" in cache.cutpoints_clean else next(iter(cache.cutpoints_clean), None)
    if dyn_cp is not None and cache.gt_eef_6d is not None:
        try:
            fwd_probe = evaluate_forward_dynamics_probe(
                cache.cutpoints_clean[dyn_cp],
                cache.cutpoints_pert[dyn_cp],
                cache.gt_eef_6d,
                cache.episode_ids,
                delta_steps=fwd_delta_steps,
                seed=seed,
            )
        except ValueError:
            fwd_probe = None

    return {
        "phase": "3D-Zero",
        "cutpoints": cutpoints_out,
        "action_alignment": action_align,
        "gauge_control_offline": gauge_block,
        "forward_dynamics_probe": fwd_probe,
        "metadata": cache.metadata,
    }


def _make_synthetic_cache(
    *,
    mode: str,
    n_episodes: int = 40,
    steps_per_ep: int = 20,
    latent_dim: int = 64,
    seed: int = 0,
) -> EpisodeProbeCache:
    """Create a realistic episode-disjoint Clean/Perturbed synthetic cache for testing."""
    rng = np.random.default_rng(int(seed))
    n = n_episodes * steps_per_ep
    episode_ids = np.repeat(np.arange(n_episodes), steps_per_ep)
    task_ids = np.repeat(np.arange(n_episodes) % 10, steps_per_ep)
    suites = np.repeat(np.array(["libero_spatial", "libero_object", "libero_goal", "libero_10"])[np.arange(n_episodes) % 4], steps_per_ep)

    # Underlying ground-truth physical trajectories + task prototypes
    task_proto = rng.normal(0.0, 1.5, size=(10, latent_dim))
    eef_6d = np.zeros((n, 6), dtype=np.float64)
    obj_3d = np.zeros((n, 3), dtype=np.float64)
    for e in range(n_episodes):
        sl = slice(e * steps_per_ep, (e + 1) * steps_per_ep)
        t_grid = np.linspace(0.0, 1.0, steps_per_ep)[:, None]
        obj = rng.uniform(-0.3, 0.3, size=(1, 3))
        start_eef = rng.uniform(-0.2, 0.2, size=(1, 6))
        eef_6d[sl] = start_eef + t_grid * np.concatenate([obj - start_eef[:, :3], np.zeros((1, 3))], axis=1)
        obj_3d[sl] = obj

    w_eef = rng.normal(0.0, 1.0, size=(6, latent_dim))
    w_obj = rng.normal(0.0, 1.0, size=(3, latent_dim))
    w_act = rng.normal(0.0, 0.4, size=(latent_dim, 7))

    z_c1_clean = (
        task_proto[task_ids]
        + eef_6d @ w_eef
        + obj_3d @ w_obj
        + rng.normal(0.0, 0.35, size=(n, latent_dim))
    )
    z_c2_clean = z_c1_clean + rng.normal(0.0, 0.2, size=(n, latent_dim))
    z_c3_clean = z_c2_clean + rng.normal(0.0, 0.15, size=(n, latent_dim))
    expert_actions = np.tanh(z_c3_clean @ w_act / math.sqrt(latent_dim))
    pred_clean = expert_actions + rng.normal(0.0, 0.05, size=expert_actions.shape)

    if mode == "linear_gauge_shift":
        # Invertible orthogonal rotation + translation: Clean->Pert drops, Pert->Pert & Gauge stay high!
        q, _ = np.linalg.qr(rng.normal(0.0, 1.0, size=(latent_dim, latent_dim)))
        shift = rng.normal(2.5, 0.5, size=(1, latent_dim))
        z_c1_pert = z_c1_clean @ q + shift + rng.normal(0.0, 0.10, size=z_c1_clean.shape)
        z_c2_pert = z_c2_clean @ q + shift + rng.normal(0.0, 0.10, size=z_c2_clean.shape)
        z_c3_pert = z_c3_clean @ q + shift + rng.normal(0.0, 0.10, size=z_c3_clean.shape)
        pred_pert = np.tanh(z_c3_pert @ w_act / math.sqrt(latent_dim))
    elif mode == "irreversible_collapse":
        # Severe rank-2 dimensional collapse + heavy noise: destroys information (Type D!)
        u_low = rng.normal(0.0, 1.0, size=(latent_dim, 2))
        proj = (z_c1_clean @ u_low) @ u_low.T / latent_dim
        z_c1_pert = 0.08 * proj + rng.normal(0.0, 1.5, size=z_c1_clean.shape)
        z_c2_pert = 0.08 * proj + rng.normal(0.0, 1.5, size=z_c2_clean.shape)
        z_c3_pert = 0.05 * proj + rng.normal(0.0, 1.5, size=z_c3_clean.shape)
        pred_pert = rng.normal(0.0, 0.5, size=expert_actions.shape)
    else:
        raise ValueError(f"Unknown synthetic mode: {mode!r}")

    return EpisodeProbeCache(
        episode_ids=episode_ids,
        task_ids=task_ids,
        suites=suites,
        cutpoints_clean={
            "C1_vision_encoder": z_c1_clean.astype(np.float32),
            "C2_vlm_fusion": z_c2_clean.astype(np.float32),
            "C3_action_head_in": z_c3_clean.astype(np.float32),
        },
        cutpoints_pert={
            "C1_vision_encoder": z_c1_pert.astype(np.float32),
            "C2_vlm_fusion": z_c2_pert.astype(np.float32),
            "C3_action_head_in": z_c3_pert.astype(np.float32),
        },
        pred_actions_clean=pred_clean.astype(np.float32),
        pred_actions_pert=pred_pert.astype(np.float32),
        expert_actions=expert_actions.astype(np.float32),
        gt_target_obj_3d=obj_3d.astype(np.float32),
        gt_eef_6d=eef_6d.astype(np.float32),
        metadata={"synthetic_mode": mode},
    )


def run_synthetic_stage3d_demo(output_json: Path) -> dict[str, Any]:
    """Run an offline end-to-end Stage 3D-Zero demo proving Type B/C vs Type D separation."""
    c_shift = _make_synthetic_cache(mode="linear_gauge_shift", seed=10)
    c_coll = _make_synthetic_cache(mode="irreversible_collapse", seed=20)

    res_shift = analyze_probe_cache(c_shift, n_cal_episodes=24, gauge_pca_dim=None, seed=10)
    res_coll = analyze_probe_cache(c_coll, n_cal_episodes=24, gauge_pca_dim=None, seed=20)

    e1 = build_attribution_entry(
        model="pi0.5",
        paradigm="flow_matching",
        operator="motion_blur",
        layer2_class="Class I",
        stage3a={"r_eng": 0.05, "cleared_type_a": False},
        stage3b={"r_id": 0.78, "delta_clean_pp": -1.0, "delta_cross_pp": -0.5},
        stage3c={"r_ood_macro": 0.25},
        stage3d_whitebox=res_shift,
    )
    e2 = build_attribution_entry(
        model="UniVLA",
        paradigm="latent_action",
        operator="motion_blur",
        layer2_class="Class I",
        stage3a={"r_eng": 0.01, "cleared_type_a": False},
        stage3b={"r_id": 0.18, "delta_clean_pp": -4.2, "delta_cross_pp": -2.1},
        stage3c={"r_ood_macro": 0.05},
        stage3d_whitebox=res_coll,
    )
    report = build_layer3_attribution_report(
        [e1, e2],
        manifest_v2_sha256="synthetic-dry-run-manifest-v2",
    )
    write_json_artifact(report, output_json)
    return report


def collect_and_analyze_libero_stage3d(args: argparse.Namespace) -> dict[str, Any]:
    """Run live Stage 3D-Zero feature capture, Shuffle Response, and Gauge Control on 5090-12~15."""
    if args.libero_repo:
        ensure_non_interactive_libero_config(args.libero_repo, assets_dir=args.assets_dir)
        sys.path.insert(0, str(Path(args.libero_repo).resolve()))
    try:
        from libero.libero import benchmark as libero_benchmark  # type: ignore
        from libero.libero.benchmark.vla_adapters import make_vla_observation  # type: ignore
        from libero.libero.envs import OffScreenRenderEnv  # type: ignore
        from libero.libero.envs.multimodal_perturbations import (  # type: ignore
            apply_image_perturbation,
            perturb_language,
        )
    except ImportError as exc:
        raise RuntimeError(
            "LIBERO-MOR runtime not found in PYTHONPATH. Pass --libero-repo /path/to/LIBERO-MOR "
            "on 5090-12~15, or run --mode analyze-cache / --mode synthetic-demo offline."
        ) from exc

    policy = load_layer3_policy(
        args.policy,
        checkpoint=args.checkpoint,
        suites=args.suites,
        policy_kwargs_json=args.policy_kwargs,
        policy_target=args.policy_target,
        seed=args.seed,
        build_kwargs_fn=build_libero_policy_kwargs,
    )
    policy_name = args.model_name or getattr(policy, "name", args.policy)

    watchdog = VRAMWatchdog()
    bench_dict = libero_benchmark.get_benchmark_dict()

    ep_ids: list[int] = []
    t_ids: list[int] = []
    suite_tags: list[str] = []
    cp_clean_buf: dict[str, list[np.ndarray]] = {}
    cp_pert_buf: dict[str, list[np.ndarray]] = {}
    act_clean_buf: list[np.ndarray] = []
    act_pert_buf: list[np.ndarray] = []
    eef_buf: list[np.ndarray] = []
    shuffle_obs_sample: list[Any] = []
    ep_counter = 0

    def _apply_obs_perturbation(obs_obj: Any, ep_seed: int, step_idx: int) -> Any:
        imgs = {k: np.array(v, copy=True) for k, v in obs_obj.images.items()}
        prop = {k: np.array(v, copy=True) for k, v in obs_obj.proprioception.items()}
        lang = str(obs_obj.language)
        op = args.operator
        if op in {"motion_blur", "defocus_blur", "gaussian_noise", "occlusion", "splash", "compression"}:
            for k in list(imgs.keys()):
                imgs[k] = apply_image_perturbation(
                    imgs[k], op, args.severity, ep_seed, frame_index=step_idx, view_key=k
                )
        elif op in {"distractor_instruction", "paraphrase", "typo", "ambiguous_instruction"}:
            lang = perturb_language(lang, op, args.severity, ep_seed)
        elif op in {"proprio_dropout_zero", "missing_proprioception"}:
            for k in list(prop.keys()):
                prop[k] = np.zeros_like(prop[k])
        elif op == "proprio_sensor_noise":
            prop = apply_8d_proprio_sensor_noise(prop, args.severity, ep_seed, step_index=step_idx)
        raw = dict(obs_obj.raw) if getattr(obs_obj, "raw", None) is not None else None
        if raw is not None:
            raw.update(imgs)
            raw.update(prop)
            raw["language_instruction"] = lang
        return type(obs_obj)(images=imgs, proprioception=prop, language=lang, raw=raw)

    def _run_wait_steps(env_obj: Any) -> Any:
        if hasattr(env_obj, "set_wait_phase"):
            env_obj.set_wait_phase(True)
        dummy = np.zeros(7, dtype=np.float32)
        dummy[-1] = -1.0
        cur_obs = None
        for _ in range(10):
            cur_obs, _, _, _ = env_obj.step(dummy)
        if hasattr(env_obj, "set_wait_phase"):
            env_obj.set_wait_phase(False)
        return cur_obs

    def _eval_live_rollout_sr(
        gauge_map: Any | None = None,
        *,
        apply_pert: bool = True,
    ) -> float:
        """Evaluate closed-loop LIBERO SR under Clean / Perturbed / W_gauge / W_shuf."""
        successes: list[int] = []
        ctx = (
            UnifiedProbeDriver(
                policy,
                cutpoints=(args.gauge_cutpoint,),
                gauge_map=gauge_map,
                gauge_cutpoint=args.gauge_cutpoint,
                store_dtype="float16",
            )
            if gauge_map is not None
            else None
        )
        try:
            drv = ctx.__enter__() if ctx is not None else None
            for suite in args.suites:
                b = bench_dict[suite]()
                n_tasks = min(b.n_tasks, args.max_tasks_per_suite) if args.max_tasks_per_suite > 0 else b.n_tasks
                for task_id in range(n_tasks):
                    task = b.get_task(task_id)
                    bddl = b.get_task_bddl_file_path(task_id)
                    init_states = b.get_task_init_states(task_id)
                    env = OffScreenRenderEnv(
                        bddl_file_name=bddl,
                        camera_heights=args.camera_height,
                        camera_widths=args.camera_width,
                        render_gpu_device_id=args.render_gpu_device_id,
                        hard_reset=False,
                        benchmark_distractor_pool=0,
                    )
                    try:
                        for seed_idx in range(args.n_seeds):
                            ep_seed = stable_seed(suite, task_id, seed_idx)
                            env.seed(ep_seed)
                            env.reset()
                            env.set_init_state(init_states[seed_idx % len(init_states)])
                            if hasattr(policy, "set_episode_context"):
                                policy.set_episode_context(
                                    suite=suite,
                                    task_id=task_id,
                                    task_name=getattr(task, "name", None),
                                    language_instruction=task.language,
                                )
                            policy.reset()
                            obs_w = _run_wait_steps(env)
                            max_steps = min(args.max_steps_per_ep, TASK_MAX_STEPS[suite])
                            succ = False
                            for step_idx in range(max_steps):
                                clean_o = make_vla_observation(obs_w, language=task.language)
                                step_o = _apply_obs_perturbation(clean_o, ep_seed, step_idx) if apply_pert else clean_o
                                if drv is not None:
                                    act, _ = drv.predict_step(step_o)
                                else:
                                    act = np.asarray(policy.predict(step_o), dtype=np.float32)
                                obs_w, _, done, _ = env.step(act)
                                if bool(env.check_success()):
                                    succ = True
                                    break
                                if done:
                                    break
                            successes.append(int(succ))
                    finally:
                        env.close()
        finally:
            if ctx is not None:
                ctx.__exit__(None, None, None)
        return float(np.mean(successes)) if successes else 0.0

    try:
        with UnifiedProbeDriver(policy, cutpoints=CANONICAL_CUTPOINTS, store_dtype="float16") as probe_driver:
            active_cps = probe_driver.active_cutpoints
            cp_clean_buf = {k: [] for k in active_cps}
            cp_pert_buf = {k: [] for k in active_cps}
            adapter_tier = probe_driver.tier

            for suite in args.suites:
                b = bench_dict[suite]()
                n_tasks = min(b.n_tasks, args.max_tasks_per_suite) if args.max_tasks_per_suite > 0 else b.n_tasks
                for task_id in range(n_tasks):
                    task = b.get_task(task_id)
                    bddl = b.get_task_bddl_file_path(task_id)
                    init_states = b.get_task_init_states(task_id)
                    # Gate 0.1 enforcement: benchmark_distractor_pool=0
                    env = OffScreenRenderEnv(
                        bddl_file_name=bddl,
                        camera_heights=args.camera_height,
                        camera_widths=args.camera_width,
                        render_gpu_device_id=args.render_gpu_device_id,
                        hard_reset=False,
                        benchmark_distractor_pool=0,
                    )
                    try:
                        for seed_idx in range(args.n_seeds):
                            ep_seed = stable_seed(suite, task_id, seed_idx)
                            env.seed(ep_seed)
                            env.reset()
                            env.set_init_state(init_states[seed_idx % len(init_states)])
                            if hasattr(policy, "set_episode_context"):
                                policy.set_episode_context(
                                    suite=suite,
                                    task_id=task_id,
                                    task_name=getattr(task, "name", None),
                                    language_instruction=task.language,
                                )
                            policy.reset()
                            obs = _run_wait_steps(env)

                            max_steps = min(args.max_steps_per_ep, TASK_MAX_STEPS[suite])
                            for step_idx in range(max_steps):
                                clean_obs = make_vla_observation(obs, language=task.language)
                                if step_idx % max(1, args.sample_stride) == 0:
                                    pert_obs = _apply_obs_perturbation(clean_obs, ep_seed, step_idx)
                                    a_clean, snap_clean = probe_driver.predict_step(clean_obs, prefer_chunk=True)
                                    a_clean = a_clean.reshape(-1)
                                    a_pert, snap_pert = probe_driver.predict_step(pert_obs, prefer_chunk=True)
                                    a_pert = a_pert.reshape(-1)
                                    if all(k in snap_clean and k in snap_pert for k in active_cps):
                                        ep_ids.append(ep_counter)
                                        t_ids.append(task_id)
                                        suite_tags.append(suite)
                                        for k in active_cps:
                                            cp_clean_buf[k].append(snap_clean[k])
                                            cp_pert_buf[k].append(snap_pert[k])
                                        act_clean_buf.append(a_clean)
                                        act_pert_buf.append(a_pert)
                                        eef_pos = np.asarray(obs.get("robot0_eef_pos", np.zeros(3)), dtype=np.float32).reshape(-1)[:3]
                                        eef_aa = quat2axisangle(np.asarray(obs.get("robot0_eef_quat", np.zeros(4)), dtype=np.float32))
                                        eef_buf.append(np.concatenate([eef_pos, eef_aa], axis=0))
                                        if len(shuffle_obs_sample) < args.shuffle_samples:
                                            shuffle_obs_sample.append(pert_obs)

                                # Step clean closed-loop trajectory without corrupting the policy chunk queue.
                                a_rollout = np.asarray(policy.predict(clean_obs), dtype=np.float32).reshape(-1)
                                obs, _, done, _ = env.step(a_rollout)
                                if bool(env.check_success()) or done:
                                    break
                            ep_counter += 1
                    finally:
                        env.close()

        cache = EpisodeProbeCache(
            episode_ids=np.asarray(ep_ids, dtype=np.int64),
            task_ids=np.asarray(t_ids, dtype=np.int64),
            suites=np.asarray(suite_tags),
            cutpoints_clean={k: np.stack(v, axis=0) for k, v in cp_clean_buf.items() if v},
            cutpoints_pert={k: np.stack(v, axis=0) for k, v in cp_pert_buf.items() if v},
            pred_actions_clean=np.stack(act_clean_buf, axis=0),
            pred_actions_pert=np.stack(act_pert_buf, axis=0),
            expert_actions=np.stack(act_clean_buf, axis=0),  # clean policy trajectory reference when GT demos absent
            gt_eef_6d=np.stack(eef_buf, axis=0),
            metadata={
                "model": policy_name,
                "adapter_tier": adapter_tier,
                "operator": args.operator,
                "severity": args.severity,
                "camera_height": args.camera_height,
                "camera_width": args.camera_width,
                "gate01_distractor_pool": 0,
                "manifest_v2_sha256": str(args.manifest_sha256),
                "vram": watchdog.check("post_collect"),
            },
        )
        cache.save(args.cache_path)

        res = analyze_probe_cache(
            cache,
            gauge_cutpoint=args.gauge_cutpoint,
            n_cal_episodes=args.n_cal_episodes,
            gauge_pca_dim=args.gauge_pca_dim if args.gauge_pca_dim > 0 else None,
            seed=args.seed,
        )
        if args.run_live_gauge and args.gauge_cutpoint in cache.cutpoints_clean:
            g_map, null_map, _ = fit_gauge_control_maps(
                cache.cutpoints_pert[args.gauge_cutpoint],
                cache.cutpoints_clean[args.gauge_cutpoint],
                cache.episode_ids,
                n_cal_episodes=args.n_cal_episodes,
                pca_dim=args.gauge_pca_dim if args.gauge_pca_dim > 0 else None,
                seed=args.seed,
            )
            sr_c = _eval_live_rollout_sr(None, apply_pert=False)
            sr_p = _eval_live_rollout_sr(None, apply_pert=True)
            sr_g = _eval_live_rollout_sr(g_map, apply_pert=True)
            sr_s = _eval_live_rollout_sr(null_map, apply_pert=True)
            res["gauge_control_live"] = {
                "cutpoint": args.gauge_cutpoint,
                "adapter_tier": adapter_tier,
                "sr_clean": sr_c,
                "sr_pert_raw": sr_p,
                "sr_pert_plus_w_gauge": sr_g,
                "sr_pert_plus_w_shuf": sr_s,
                "r_gauge": compute_recovery_ratio(sr_c, sr_p, sr_g),
                "r_shuf_null": compute_recovery_ratio(sr_c, sr_p, sr_s),
            }
        if len(shuffle_obs_sample) >= 4:
            if hasattr(policy, "predict_chunk"):
                def _stateless_predict(o: Any) -> np.ndarray:
                    ch = np.asarray(policy.predict_chunk(o), dtype=np.float32)
                    return ch[0] if ch.ndim >= 2 else ch
            else:
                def _stateless_predict(o: Any) -> np.ndarray:
                    policy.reset()
                    return np.asarray(policy.predict(o), dtype=np.float32)
            res["condition_shuffle_delta_sep"] = run_condition_shuffle_probe(
                _stateless_predict, shuffle_obs_sample, seed=args.seed
            )

        entry = build_attribution_entry(
            model=policy_name,
            paradigm=args.paradigm,
            operator=args.operator,
            stage3d_whitebox=res,
        )
        report = build_layer3_attribution_report(
            [entry],
            manifest_v2_sha256=args.manifest_sha256,
            model_io_contracts_ref=args.model_io_contracts_ref,
        )
        write_json_artifact(report, args.output_json)
        return report
    finally:
        policy.close()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="VLA-Diag v2.0 Stage 3D-Zero White-Box Probe Runner")
    p.add_argument("--mode", choices=["synthetic-demo", "analyze-cache", "collect-libero"], default="synthetic-demo")
    p.add_argument("--cache-path", type=Path, default=Path("artifacts/probe_cache.npz"))
    p.add_argument("--output-json", type=Path, default=Path("artifacts/layer3_attribution_report.json"))
    p.add_argument("--libero-repo", type=str, default=None)
    p.add_argument("--assets-dir", type=str, default=None, help="Override LIBERO MuJoCo assets directory")
    p.add_argument("--policy", type=str, default="pi05")
    p.add_argument("--checkpoint", type=str, default=None)
    p.add_argument("--policy-kwargs", type=str, default=None, help="JSON dict forwarded to create_policy")
    p.add_argument("--policy-target", type=str, default=None, help="module:factory for external policy")
    p.add_argument("--model-name", type=str, default="pi0.5")
    p.add_argument("--paradigm", type=str, default="flow_matching")
    p.add_argument("--operator", type=str, default="motion_blur")
    p.add_argument("--severity", type=int, default=3)
    p.add_argument("--suites", nargs="+", default=["libero_spatial", "libero_10"])
    p.add_argument("--max-tasks-per-suite", type=int, default=10)
    p.add_argument("--n-seeds", type=int, default=3)
    p.add_argument("--max-steps-per-ep", type=int, default=120)
    p.add_argument("--sample-stride", type=int, default=4)
    p.add_argument("--shuffle-samples", type=int, default=32)
    p.add_argument("--camera-height", type=int, default=256)
    p.add_argument("--camera-width", type=int, default=256)
    p.add_argument("--render-gpu-device-id", type=int, default=0)
    p.add_argument("--manifest-sha256", type=str, default="unpinned")
    p.add_argument("--model-io-contracts-ref", type=str, default="artifacts/model_io_contracts.json")
    p.add_argument("--gauge-cutpoint", type=str, default="C1_vision_encoder")
    p.add_argument("--n-cal-episodes", type=int, default=64)
    p.add_argument("--gauge-pca-dim", type=int, default=128)
    p.add_argument("--run-live-gauge", action="store_true", help="Also execute live closed-loop W_gauge vs W_shuf rollouts")
    p.add_argument("--seed", type=int, default=0)
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.mode == "synthetic-demo":
        report = run_synthetic_stage3d_demo(args.output_json)
        for item in report["attributions"]:
            c1 = item["stage3d_whitebox"]["cutpoints"]["C1_vision_encoder"]
            gc = item["stage3d_whitebox"]["gauge_control_offline"]
            print(
                f"[{item['model']} | {item['final_attribution_tag']}] "
                f"SRS: {c1['srs_clean']:.1f}->{c1['srs_pert']:.1f} | "
                f"CKA={c1['cka_clean_pert']:.3f} | kNN15={c1['knn15_overlap']:.3f} | "
                f"Ridge(C->P / P->P)={c1['ridge_clean_to_pert_r2']['action']:.3f}/{c1['ridge_pert_to_pert_r2']['action']:.3f} | "
                f"GaugeR2(match/shuf)={gc['offline_r2_matched']:.3f}/{gc['offline_r2_shuffled_null']:.3f}"
            )
        print(f"Wrote synthetic Stage 3D report -> {args.output_json}")
        return 0

    if args.mode == "analyze-cache":
        cache = EpisodeProbeCache.load(args.cache_path)
        res = analyze_probe_cache(
            cache,
            gauge_cutpoint=args.gauge_cutpoint,
            n_cal_episodes=args.n_cal_episodes,
            gauge_pca_dim=args.gauge_pca_dim if args.gauge_pca_dim > 0 else None,
            seed=args.seed,
        )
        entry = build_attribution_entry(
            model=args.model_name,
            paradigm=args.paradigm,
            operator=args.operator,
            stage3d_whitebox=res,
        )
        eff_sha = (
            args.manifest_sha256
            if args.manifest_sha256 and args.manifest_sha256 != "unpinned"
            else str(cache.metadata.get("manifest_v2_sha256", "unpinned"))
        )
        report = build_layer3_attribution_report(
            [entry],
            manifest_v2_sha256=eff_sha,
            model_io_contracts_ref=args.model_io_contracts_ref,
        )
        write_json_artifact(report, args.output_json)
        print(f"Wrote Stage 3D-Zero report -> {args.output_json}")
        return 0

    collect_and_analyze_libero_stage3d(args)
    print(f"Collected probe cache -> {args.cache_path} and wrote Stage 3D-Zero report -> {args.output_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
