"""INTACT-inspired representation geometry & structure alignment probes (Pillars 1 & 3).

Pure NumPy / stdlib implementation (runs identically on CPU or 5090 nodes without scipy):
- Pillar 1 (INTACT Eq. 6 & Table XIV):
  * Effective rank ``r_eff = exp(-sum(p_i log p_i))`` from centered covariance eigenvalues.
  * Radial CV ``eta = std(||z||_2) / mean(||z||_2)`` and exact chi-distribution ``eta_chi(r_eff)``.
  * Spectral-Radial Score ``SRS = 100 * (r_eff / d) * exp(-|log(eta / eta_chi(r_eff))|)``.
  * Mean pairwise cosine similarity and mean per-dimension latent std ``sigma_bar``.
- Pillar 3 (INTACT Sec. III-D, Fig. 5 & Table XVIII/XIX):
  * Centered Linear CKA (automatically picks primal O(N d^2) or dual O(N^2 d) form).
  * Mean cosine drift ``1 - cos(z_clean, z_pert)``.
  * Standardized kNN-k neighborhood overlap ``O_k`` (default k=15, self-excluded, chunked).
  * Pointwise coefficient of determination ``R^2_act`` on native action coordinates.
  * Multi-cutpoint layer-wise collapse profiler (``C1_vision_encoder -> C2_vlm_fusion -> C3_action_head_in``).
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Pillar 1: Geometric Health (SRS, Effective Rank, Radial CV, Pairwise Cosine)
# ---------------------------------------------------------------------------


def chi_radial_cv(k: float) -> float:
    """Exact theoretical radial coefficient of variation of a chi(k) distribution.

    For X ~ chi(k): E[X] = sqrt(2) * Gamma((k+1)/2) / Gamma(k/2), E[X^2] = k,
    so CV = sqrt(k / E[X]^2 - 1). Switches to exact 2-term Stirling expansion for k > 500
    (matching exact lgamma to < 1e-11 at k = 500 without cancellation error).
    """
    kf = float(max(k, 1e-6))
    if kf > 500.0:
        return float((1.0 / math.sqrt(2.0 * kf)) * (1.0 + 1.0 / (8.0 * kf)))
    log_mean = 0.5 * math.log(2.0) + math.lgamma(0.5 * (kf + 1.0)) - math.lgamma(0.5 * kf)
    ratio = kf * math.exp(-2.0 * log_mean)
    return float(math.sqrt(max(ratio - 1.0, 1e-15)))


def effective_rank(z: np.ndarray, *, eps: float = 1e-12) -> float:
    """Spectral entropy effective rank ``r_eff = exp(-sum(tilde_lambda * log(tilde_lambda)))``."""
    arr = np.asarray(z, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        raise ValueError(f"Expected 2-D array (N>=2, D), got {arr.shape}")
    centered = arr - np.mean(arr, axis=0, keepdims=True)
    # Use singular values of centered matrix: eigenvalues of cov = s^2 / (N - 1).
    s = np.linalg.svd(centered, full_matrices=False, compute_uv=False)
    eig = s ** 2
    total = float(np.sum(eig))
    if total <= eps:
        return 1.0
    p = eig / total
    p = p[p > eps]
    entropy = -float(np.sum(p * np.log(p)))
    return float(math.exp(entropy))


def mean_pairwise_cosine(
    z: np.ndarray,
    *,
    max_samples: int = 2048,
    seed: int = 0,
    eps: float = 1e-12,
) -> float:
    """Mean off-diagonal pairwise cosine similarity (INTACT Table XIV ``Cos.``)."""
    arr = np.asarray(z, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        return float("nan")
    n = arr.shape[0]
    if n > max_samples:
        rng = np.random.default_rng(int(seed))
        arr = arr[rng.choice(n, size=max_samples, replace=False)]
        n = max_samples
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    unit = arr / np.maximum(norms, eps)
    # Sum of all pairwise cosines minus diagonal = ||sum(unit)||^2 - N.
    sum_vec = np.sum(unit, axis=0)
    total_pairs_sum = float(np.dot(sum_vec, sum_vec) - n)
    return float(total_pairs_sum / (n * (n - 1)))


def compute_representation_geometry(
    z: np.ndarray,
    *,
    nominal_dim: int | None = None,
    eps: float = 1e-12,
) -> dict[str, float]:
    """Compute INTACT Eq. (6) + Table XIV representation geometry diagnostics.

    Args:
        z: Latent matrix of shape ``(N, D)``.
        nominal_dim: Denominator ``d`` in ``SRS = 100 * (r_eff / d) * exp(...)``.
                     Defaults to ``z.shape[1]`` (INTACT uses ``d=192`` for its 192-D latent).
    """
    arr = np.asarray(z, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[0] < 2:
        raise ValueError(f"Expected 2-D latent array (N>=2, D), got {arr.shape}")
    d = int(nominal_dim) if nominal_dim is not None else int(arr.shape[1])

    centered = arr - np.mean(arr, axis=0, keepdims=True)
    r_eff = effective_rank(centered, eps=eps)

    # Radial CV on centered latents (matches INTACT endpoint-latent geometry convention).
    radii = np.linalg.norm(centered, axis=1)
    mean_r = float(np.mean(radii))
    std_r = float(np.std(radii, ddof=0))
    eta = float(std_r / max(mean_r, eps))
    eta_ref = chi_radial_cv(r_eff)
    radial_penalty = math.exp(-abs(math.log(max(eta, eps) / max(eta_ref, eps))))
    srs = 100.0 * (r_eff / max(1, d)) * radial_penalty

    dim_std = float(np.mean(np.std(arr, axis=0, ddof=0)))
    pair_cos = mean_pairwise_cosine(arr, eps=eps)

    return {
        "n_samples": int(arr.shape[0]),
        "dim": int(arr.shape[1]),
        "r_eff": float(r_eff),
        "r_eff_ratio": float(r_eff / max(1, d)),
        "radial_cv": float(eta),
        "chi_radial_cv_ref": float(eta_ref),
        "radial_shell_score": float(radial_penalty),
        "srs": float(srs),
        "mean_dim_std": float(dim_std),
        "mean_pairwise_cosine": float(pair_cos),
    }


# ---------------------------------------------------------------------------
# Pillar 3: Centered Linear CKA, Cosine Drift, Standardized kNN-15, Action R^2
# ---------------------------------------------------------------------------


def centered_linear_cka(x: np.ndarray, y: np.ndarray, *, eps: float = 1e-12) -> float:
    """Centered Linear CKA between paired matrices ``x (N, D1)`` and ``y (N, D2)``.

    Uses the primal cross-covariance formulation when ``max(D1, D2) <= N`` so large N
    never allocates an ``N x N`` Gram matrix.
    """
    ax = np.asarray(x, dtype=np.float64)
    ay = np.asarray(y, dtype=np.float64)
    if ax.ndim != 2 or ay.ndim != 2 or ax.shape[0] != ay.shape[0]:
        raise ValueError(f"CKA requires paired 2-D arrays with same N; got {ax.shape} vs {ay.shape}")
    if ax.shape[0] < 2:
        return float("nan")

    xc = ax - np.mean(ax, axis=0, keepdims=True)
    yc = ay - np.mean(ay, axis=0, keepdims=True)
    n, d1 = xc.shape
    d2 = yc.shape[1]

    if max(d1, d2) <= n:
        xty = xc.T @ yc
        xtx = xc.T @ xc
        yty = yc.T @ yc
        num = float(np.sum(xty * xty))
        denom = math.sqrt(float(np.sum(xtx * xtx)) * float(np.sum(yty * yty)))
    else:
        kx = xc @ xc.T
        ky = yc @ yc.T
        num = float(np.sum(kx * ky))
        denom = math.sqrt(float(np.sum(kx * kx)) * float(np.sum(ky * ky)))

    if denom <= eps:
        return float("nan")
    return float(np.clip(num / denom, 0.0, 1.0))


def mean_cosine_drift(z_clean: np.ndarray, z_pert: np.ndarray, *, eps: float = 1e-12) -> dict[str, float]:
    """Paired sample-wise cosine drift ``1 - cos(z_clean, z_pert)`` and relative L2 shift."""
    a = np.asarray(z_clean, dtype=np.float64)
    b = np.asarray(z_pert, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 2:
        raise ValueError(f"Cosine drift requires identical 2-D shapes; got {a.shape} vs {b.shape}")
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    cos = np.sum(a * b, axis=1) / np.maximum(na * nb, eps)
    cos = np.clip(cos, -1.0, 1.0)
    drift = 1.0 - cos
    rel_l2 = np.linalg.norm(b - a, axis=1) / np.maximum(na, eps)
    return {
        "mean_cosine_sim": float(np.mean(cos)),
        "cosine_drift": float(np.mean(drift)),
        "cosine_drift_p90": float(np.quantile(drift, 0.90)),
        "relative_l2_shift": float(np.mean(rel_l2)),
    }


def _standardize_cols(x: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    mu = np.mean(x, axis=0, keepdims=True)
    sd = np.std(x, axis=0, keepdims=True)
    return (x - mu) / np.where(sd > eps, sd, 1.0)


def _topk_neighbor_indices(x_std: np.ndarray, k: int, chunk_size: int = 1024) -> np.ndarray:
    """Return ``(N, k)`` Euclidean nearest-neighbor indices excluding self (chunked for memory)."""
    n = x_std.shape[0]
    k_eff = min(k, n - 1)
    sq_norms = np.sum(x_std * x_std, axis=1)
    out = np.empty((n, k_eff), dtype=np.int64)
    for start in range(0, n, chunk_size):
        end = min(n, start + chunk_size)
        # ||a - b||^2 = ||a||^2 + ||b||^2 - 2 a.b
        dists = (
            sq_norms[start:end, None]
            + sq_norms[None, :]
            - 2.0 * (x_std[start:end] @ x_std.T)
        )
        # Mask self-distance so query point is strictly excluded (INTACT Sec. III-D).
        row_ids = np.arange(end - start)
        dists[row_ids, start + row_ids] = np.inf
        part = np.argpartition(dists, kth=k_eff - 1, axis=1)[:, :k_eff]
        out[start:end] = part
    return out


def standardized_knn_overlap(
    x: np.ndarray,
    y: np.ndarray,
    *,
    k: int = 15,
    max_samples: int = 4096,
    seed: int = 0,
) -> float:
    """INTACT standardized kNN-15 overlap ``O_15 = mean_i |N_k(x_i) ∩ N_k(y_i)| / k``."""
    ax = np.asarray(x, dtype=np.float64)
    ay = np.asarray(y, dtype=np.float64)
    if ax.ndim != 2 or ay.ndim != 2 or ax.shape[0] != ay.shape[0]:
        raise ValueError(f"kNN overlap requires paired 2-D arrays with same N; got {ax.shape} vs {ay.shape}")
    n = ax.shape[0]
    if n <= 2:
        return float("nan")
    if n > max_samples:
        rng = np.random.default_rng(int(seed))
        idx = rng.choice(n, size=max_samples, replace=False)
        ax = ax[idx]
        ay = ay[idx]
        n = max_samples
    k_eff = min(int(k), n - 1)
    nx = _topk_neighbor_indices(_standardize_cols(ax), k_eff)
    ny = _topk_neighbor_indices(_standardize_cols(ay), k_eff)
    overlaps = np.empty(n, dtype=np.float64)
    for i in range(n):
        overlaps[i] = len(set(nx[i].tolist()).intersection(ny[i].tolist())) / float(k_eff)
    return float(np.mean(overlaps))


def pointwise_r2(y_true: np.ndarray, y_pred: np.ndarray, *, eps: float = 1e-12) -> float:
    """Global pointwise R^2 across flattened native coordinates (INTACT ``R^2_act``)."""
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.asarray(y_pred, dtype=np.float64)
    if yt.shape != yp.shape:
        raise ValueError(f"R^2 requires matching shapes; got {yt.shape} vs {yp.shape}")
    ss_res = float(np.sum((yt - yp) ** 2))
    mu = np.mean(yt, axis=0, keepdims=True)
    ss_tot = float(np.sum((yt - mu) ** 2))
    if ss_tot <= eps:
        return float("nan")
    return float(1.0 - ss_res / ss_tot)


def compute_action_alignment(
    pred_actions: np.ndarray,
    expert_actions: np.ndarray,
    *,
    knn_k: int = 15,
) -> dict[str, float]:
    """INTACT Sec. III-D predicted-vs-expert action alignment bundle (R^2, CKA, kNN-15)."""
    pa = np.asarray(pred_actions, dtype=np.float64)
    ea = np.asarray(expert_actions, dtype=np.float64)
    if pa.ndim > 2:
        pa = pa.reshape(pa.shape[0], -1)
    if ea.ndim > 2:
        ea = ea.reshape(ea.shape[0], -1)
    return {
        "action_r2": pointwise_r2(ea, pa),
        "action_cka": centered_linear_cka(pa, ea),
        "action_knn15": standardized_knn_overlap(pa, ea, k=knn_k),
        "action_mse": float(np.mean((pa - ea) ** 2)),
    }


def profile_layerwise_collapse(
    clean_by_cutpoint: Mapping[str, np.ndarray],
    pert_by_cutpoint: Mapping[str, np.ndarray],
    *,
    cutpoint_order: Sequence[str] = ("C1_vision_encoder", "C2_vlm_fusion", "C3_action_head_in"),
    knn_k: int = 15,
) -> dict[str, dict[str, Any]]:
    """Compute Pillar 1 + Pillar 3 diagnostics across all available internal cutpoints."""
    keys = [k for k in cutpoint_order if k in clean_by_cutpoint and k in pert_by_cutpoint]
    for k in clean_by_cutpoint:
        if k in pert_by_cutpoint and k not in keys:
            keys.append(k)

    profile: dict[str, dict[str, Any]] = {}
    for cp in keys:
        zc = np.asarray(clean_by_cutpoint[cp], dtype=np.float64)
        zp = np.asarray(pert_by_cutpoint[cp], dtype=np.float64)
        geom_c = compute_representation_geometry(zc)
        geom_p = compute_representation_geometry(zp)
        drift = mean_cosine_drift(zc, zp)
        profile[cp] = {
            "srs_clean": geom_c["srs"],
            "srs_pert": geom_p["srs"],
            "srs_delta": geom_p["srs"] - geom_c["srs"],
            "r_eff_clean": geom_c["r_eff"],
            "r_eff_pert": geom_p["r_eff"],
            "radial_cv_clean": geom_c["radial_cv"],
            "radial_cv_pert": geom_p["radial_cv"],
            "mean_pairwise_cosine_clean": geom_c["mean_pairwise_cosine"],
            "mean_pairwise_cosine_pert": geom_p["mean_pairwise_cosine"],
            "cka_clean_pert": centered_linear_cka(zc, zp),
            "knn15_overlap": standardized_knn_overlap(zc, zp, k=knn_k),
            "cosine_drift": drift["cosine_drift"],
            "relative_l2_shift": drift["relative_l2_shift"],
        }
    return profile
