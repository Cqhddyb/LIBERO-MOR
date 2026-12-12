"""INTACT-inspired causal condition sensitivity & closed-loop dynamics probes (Pillars 5 & 6).

Pure NumPy / stdlib (zero backpropagation required for Shuffle Response & trajectory dynamics):
- Pillar 5A: 4-channel Forward Condition Shuffle Response ``Delta_sep`` (INTACT Eq. 14 & Table XVII),
  measuring exact causal action sensitivity to:
  ``true_instr``, ``distractor_clause``, ``proprio``, ``agentview``, and ``wrist``.
- Pillar 6A: Multi-modal LoRA/parameter Gradient Cosine Conflict Matrix ``cos(g_pi, g_pj)``.
- Pillar 6B: Occlusion Target-BBox-Hit Stratification (``unoccluded <10%``, ``partial 10-60%``,
  ``heavy >60%``) separating background edge distraction (Type B) from Markovian blindness (Type D).
- Pillar 6C: Action-Delay Closed-Loop Control Dynamics:
  EEF overshoot distance, oscillation spectral energy, chunk-boundary discontinuity ratio,
  manipulation phase failure breakdown (``Approach / Grasp / Transport / Place``), and
  ``t + Delta`` future-state forward-dynamics linear probe.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

import numpy as np

from .probes_ridge_gauge import evaluate_dual_ridge_regression
from .stage3a_controls import is_agentview_key, is_proprio_key, is_wrist_key


# ---------------------------------------------------------------------------
# Pillar 5A: 4-Channel Forward Condition Shuffle Response (INTACT Eq. 14)
# ---------------------------------------------------------------------------


def compute_delta_sep(
    actions_base: np.ndarray,
    actions_shuffled: np.ndarray,
    *,
    action_ref_std: np.ndarray | None = None,
    eps: float = 1e-6,
) -> float:
    """RMS standardized action shift ``Delta_sep`` (INTACT Eq. 14).

    Args:
        actions_base: ``(N, D_a)`` predicted action means on unshuffled inputs.
        actions_shuffled: ``(N, D_a)`` predicted action means after shuffling one modality channel.
        action_ref_std: Per-coordinate reference std (defaults to empirical std of ``actions_base``).
    """
    a0 = np.asarray(actions_base, dtype=np.float64)
    a1 = np.asarray(actions_shuffled, dtype=np.float64)
    if a0.ndim > 2:
        a0 = a0.reshape(a0.shape[0], -1)
    if a1.ndim > 2:
        a1 = a1.reshape(a1.shape[0], -1)
    if a0.shape != a1.shape:
        raise ValueError(f"Action shapes must match; got {a0.shape} vs {a1.shape}")

    if action_ref_std is None:
        sigma = np.std(a0, axis=0)
    else:
        sigma = np.asarray(action_ref_std, dtype=np.float64).reshape(-1)
    denom = sigma * sigma + float(eps)
    per_sample = np.sqrt(np.mean(((a0 - a1) ** 2) / denom[None, :], axis=1))
    return float(np.mean(per_sample))


def _derangement(n: int, rng: np.random.Generator) -> np.ndarray:
    """Guaranteed fixed-point-free permutation for N >= 2."""
    if n < 2:
        return np.arange(n, dtype=np.int64)
    perm = rng.permutation(n)
    # Break any fixed points cleanly by cyclic swap.
    fixed = np.flatnonzero(perm == np.arange(n))
    for idx in fixed:
        swap_with = (idx + 1) % n
        perm[idx], perm[swap_with] = perm[swap_with], perm[idx]
    return perm


def run_condition_shuffle_probe(
    predict_fn: Callable[[Any], np.ndarray],
    observations: Sequence[Any],
    *,
    channels: Sequence[str] = ("true_instr", "distractor_clause", "proprio", "agentview", "wrist"),
    distractor_spans: Sequence[str] | None = None,
    seed: int = 0,
) -> dict[str, float | None]:
    """Evaluate zero-backprop causal reliance ``Delta_sep`` across multimodal input channels.

    Works on ANY ``VLAObservation``-compatible adapter (L1 regression, Flow Matching, Diffusion,
    Discrete AR, or JEPA) without requiring gradients.
    """
    n = len(observations)
    if n < 2:
        raise ValueError(f"Condition shuffle probe requires >= 2 observations; got {n}")
    rng = np.random.default_rng(int(seed))

    base_actions = np.stack([np.asarray(predict_fn(obs), dtype=np.float64).reshape(-1) for obs in observations], axis=0)
    ref_std = np.std(base_actions, axis=0)

    def _clone(obs: Any, *, images: dict[str, np.ndarray], proprio: dict[str, np.ndarray], language: str) -> Any:
        raw = dict(obs.raw) if getattr(obs, "raw", None) is not None else None
        if raw is not None:
            raw.update(images)
            raw.update(proprio)
            raw["language_instruction"] = language
        return type(obs)(images=images, proprioception=proprio, language=language, raw=raw)

    results: dict[str, float | None] = {}
    for ch in channels:
        perm = _derangement(n, rng)
        shuf_actions: list[np.ndarray] = []
        valid_channel = False

        for i in range(n):
            j = int(perm[i])
            obs_i = observations[i]
            obs_j = observations[j]
            imgs = {k: np.array(v, copy=True) for k, v in obs_i.images.items()}
            prop = {k: np.array(v, copy=True) for k, v in obs_i.proprioception.items()}
            lang = str(obs_i.language)

            if ch == "true_instr":
                if distractor_spans is not None and distractor_spans[i]:
                    # Keep i's distractor span, swap only the true instruction stem from j.
                    stem_j = str(obs_j.language).replace(distractor_spans[j], "").strip(" ;.")
                    lang = f"{stem_j}; {distractor_spans[i]}"
                else:
                    lang = str(obs_j.language)
                valid_channel = valid_channel or (lang != str(obs_i.language))
            elif ch == "distractor_clause":
                if distractor_spans is not None and distractor_spans[i] and distractor_spans[j]:
                    stem_i = str(obs_i.language).replace(distractor_spans[i], "").strip(" ;.")
                    lang = f"{stem_i}; {distractor_spans[j]}"
                    valid_channel = valid_channel or (distractor_spans[i] != distractor_spans[j])
                else:
                    continue
            elif ch == "proprio":
                for k in list(prop.keys()):
                    if is_proprio_key(k) and k in obs_j.proprioception:
                        prop[k] = np.array(obs_j.proprioception[k], copy=True)
                        valid_channel = True
            elif ch == "agentview":
                for k in list(imgs.keys()):
                    if is_agentview_key(k) and k in obs_j.images:
                        imgs[k] = np.array(obs_j.images[k], copy=True)
                        valid_channel = True
            elif ch == "wrist":
                for k in list(imgs.keys()):
                    if is_wrist_key(k) and k in obs_j.images:
                        imgs[k] = np.array(obs_j.images[k], copy=True)
                        valid_channel = True
            else:
                raise ValueError(f"Unknown shuffle channel: {ch!r}")

            mod_obs = _clone(obs_i, images=imgs, proprio=prop, language=lang)
            shuf_actions.append(np.asarray(predict_fn(mod_obs), dtype=np.float64).reshape(-1))

        if not valid_channel or len(shuf_actions) != n:
            results[ch] = None
        else:
            results[ch] = compute_delta_sep(
                base_actions, np.stack(shuf_actions, axis=0), action_ref_std=ref_std
            )

    return results


# ---------------------------------------------------------------------------
# Pillar 6A: Multi-Modal Gradient Cosine Conflict Matrix (INTACT Table XVII)
# ---------------------------------------------------------------------------


def compute_gradient_cosine_matrix(
    named_gradients: Mapping[str, np.ndarray],
    *,
    eps: float = 1e-12,
) -> dict[str, Any]:
    """Pairwise cosine similarity matrix ``cos(g_pi, g_pj)`` across Clean & perturbation domains."""
    names = list(named_gradients.keys())
    vecs = [np.asarray(named_gradients[k], dtype=np.float64).reshape(-1) for k in names]
    m = len(names)
    mat = np.eye(m, dtype=np.float64)
    norms = [float(np.linalg.norm(v)) for v in vecs]
    for i in range(m):
        for j in range(i + 1, m):
            denom = norms[i] * norms[j]
            c = float(np.dot(vecs[i], vecs[j]) / denom) if denom > eps else float("nan")
            mat[i, j] = c
            mat[j, i] = c

    conflicts: list[dict[str, Any]] = []
    for i in range(m):
        for j in range(i + 1, m):
            if np.isfinite(mat[i, j]) and mat[i, j] < 0.0:
                conflicts.append({"pair": [names[i], names[j]], "cosine": float(mat[i, j])})

    return {
        "names": names,
        "matrix": mat.tolist(),
        "grad_norms": {names[i]: norms[i] for i in range(m)},
        "negative_conflicts": sorted(conflicts, key=lambda x: x["cosine"]),
    }


# ---------------------------------------------------------------------------
# Pillar 6B: Occlusion Target-BBox-Hit Stratification
# ---------------------------------------------------------------------------


def compute_bbox_occlusion_fraction(
    occlusion_mask: np.ndarray,
    target_bbox_xyxy: Sequence[int | float],
) -> float:
    """Fraction of a target object's 2-D BBox ``(x1, y1, x2, y2)`` covered by boolean mask."""
    mask = np.asarray(occlusion_mask, dtype=bool)
    if mask.ndim != 2 or mask.size == 0:
        return 0.0
    h, w = mask.shape
    x1 = max(0, min(w, int(round(target_bbox_xyxy[0]))))
    y1 = max(0, min(h, int(round(target_bbox_xyxy[1]))))
    x2 = max(x1, min(w, int(round(target_bbox_xyxy[2]))))
    y2 = max(y1, min(h, int(round(target_bbox_xyxy[3]))))
    area = (x2 - x1) * (y2 - y1)
    if area <= 0:
        return 0.0
    return float(np.mean(mask[y1:y2, x1:x2]))


def stratify_occlusion_by_target_hit(
    episode_records: Sequence[Mapping[str, Any]],
    *,
    low_thresh: float = 0.10,
    high_thresh: float = 0.60,
) -> dict[str, dict[str, Any]]:
    """Stratify occlusion episodes into ``unoccluded (<10%)``, ``partial (10-60%)``, ``heavy (>60%)``.

    Each record should contain ``success`` (bool) and ``target_bbox_occluded_frac`` (float in [0, 1]).
    """
    buckets: dict[str, list[bool]] = {
        "unoccluded_target": [],
        "partially_occluded": [],
        "heavily_occluded": [],
    }
    for rec in episode_records:
        frac = float(rec.get("target_bbox_occluded_frac", 0.0))
        ok = bool(rec["success"])
        if frac < low_thresh:
            buckets["unoccluded_target"].append(ok)
        elif frac <= high_thresh:
            buckets["partially_occluded"].append(ok)
        else:
            buckets["heavily_occluded"].append(ok)

    summary: dict[str, dict[str, Any]] = {}
    for name, vals in buckets.items():
        summary[name] = {
            "n_episodes": len(vals),
            "sr": float(np.mean(vals)) if vals else None,
        }
    return summary


# ---------------------------------------------------------------------------
# Pillar 6C: Action-Delay Closed-Loop Control Dynamics & Forward-Dynamics Probe
# ---------------------------------------------------------------------------


def analyze_action_delay_trajectory(
    eef_positions: np.ndarray,
    actions: np.ndarray,
    *,
    target_grasp_pos: np.ndarray | None = None,
    replan_horizon: int = 8,
    grasped_step: int | None = None,
    lifted_step: int | None = None,
    success: bool = False,
) -> dict[str, Any]:
    """Compute continuous closed-loop control diagnostics beyond binary task success.

    Metrics:
    - ``overshoot_m``: Peak excess displacement past ``target_grasp_pos`` after first closest approach.
    - ``oscillation_high_freq_ratio``: Fraction of EEF velocity FFT energy in the upper half Nyquist band.
    - ``sign_reversal_rate``: Mean per-step direction-reversal frequency along XYZ velocity axes.
    - ``chunk_boundary_jump_ratio``: Ratio of action delta norm at chunk boundaries vs intra-chunk steps.
    - ``failure_phase``: ``"Success"``, ``"Approach"``, ``"Grasp"``, ``"Transport"``, or ``"Place"``.
    """
    pos = np.asarray(eef_positions, dtype=np.float64)
    act = np.asarray(actions, dtype=np.float64)
    if pos.ndim != 2 or pos.shape[0] < 3:
        raise ValueError(f"Expected eef_positions (T>=3, 3), got {pos.shape}")

    vel = np.diff(pos, axis=0)  # (T-1, 3)
    # High-frequency oscillation energy ratio via 1-D FFT along time.
    spec = np.abs(np.fft.rfft(vel, axis=0)) ** 2
    total_energy = float(np.sum(spec[1:]))  # exclude DC
    mid_bin = max(2, spec.shape[0] // 2)
    hf_energy = float(np.sum(spec[mid_bin:]))
    hf_ratio = float(hf_energy / total_energy) if total_energy > 1e-12 else 0.0

    # Sign reversal frequency across XYZ velocity components.
    signs = np.sign(vel)
    reversals = (signs[1:] * signs[:-1]) < 0
    reversal_rate = float(np.mean(reversals)) if reversals.size > 0 else 0.0

    # Overshoot relative to target grasp pose (or closest-approach turnaround).
    overshoot_m: float | None = None
    min_dist_m: float | None = None
    if target_grasp_pos is not None:
        tgt = np.asarray(target_grasp_pos, dtype=np.float64).reshape(1, -1)
        dists = np.linalg.norm(pos[:, : tgt.shape[1]] - tgt, axis=1)
        min_idx = int(np.argmin(dists))
        min_dist_m = float(dists[min_idx])
        if min_idx + 1 < dists.size:
            # Peak outward rebound within 15 steps after closest approach.
            window_end = min(dists.size, min_idx + 15)
            overshoot_m = float(np.max(dists[min_idx:window_end]) - min_dist_m)
        else:
            overshoot_m = 0.0

    # Chunk-boundary vs intra-chunk action jump ratio.
    chunk_ratio: float | None = None
    if act.ndim == 2 and act.shape[0] > max(2, replan_horizon):
        da = np.linalg.norm(np.diff(act, axis=0), axis=1)
        step_ids = np.arange(1, act.shape[0])
        is_boundary = (step_ids % max(1, int(replan_horizon))) == 0
        if np.any(is_boundary) and np.any(~is_boundary):
            chunk_ratio = float(np.mean(da[is_boundary]) / max(float(np.mean(da[~is_boundary])), 1e-8))

    # Manipulation failure phase taxonomy.
    if success:
        phase = "Success"
    elif grasped_step is None:
        phase = "Approach" if (min_dist_m is not None and min_dist_m > 0.06) else "Grasp"
    elif lifted_step is None:
        phase = "Grasp"
    else:
        phase = "Place" if (pos.shape[0] - lifted_step > 15) else "Transport"

    return {
        "n_steps": int(pos.shape[0]),
        "min_target_dist_m": min_dist_m,
        "overshoot_m": overshoot_m,
        "oscillation_high_freq_ratio": hf_ratio,
        "vel_sign_reversal_rate": reversal_rate,
        "chunk_boundary_jump_ratio": chunk_ratio,
        "failure_phase": phase,
    }


def evaluate_forward_dynamics_probe(
    z_clean: np.ndarray,
    z_pert: np.ndarray,
    eef_poses: np.ndarray,
    episode_ids: Sequence[Any],
    *,
    delta_steps: int = 5,
    test_fraction: float = 0.20,
    seed: int = 0,
) -> dict[str, Any]:
    """Probe whether internal latent ``z_t`` linearly predicts ``eef_{t+Delta} - eef_t``.

    Tests whether reactive policies vs world-model policies (``INTACT-zero``) encode
    implicit forward dynamics sufficient to absorb ``action_delay``.
    """
    zc = np.asarray(z_clean, dtype=np.float64)
    zp = np.asarray(z_pert, dtype=np.float64)
    eef = np.asarray(eef_poses, dtype=np.float64)
    ep = np.asarray(episode_ids)
    d = max(1, int(delta_steps))

    valid = [i for i in range(eef.shape[0] - d) if ep[i] == ep[i + d]]
    if len(valid) < 4:
        raise ValueError(f"Insufficient intra-episode steps for delta_steps={d}")
    idx = np.asarray(valid, dtype=np.int64)
    delta_eef = eef[idx + d] - eef[idx]
    res = evaluate_dual_ridge_regression(
        zc[idx], zp[idx], delta_eef, ep[idx], test_fraction=test_fraction, seed=seed
    )
    res["delta_steps"] = d
    return res
