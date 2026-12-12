"""INTACT-inspired episode-disjoint dual Ridge probes & closed-loop Gauge Control (Pillars 2 & 4).

Pure NumPy deterministic closed-form linear solvers (zero sklearn dependency):
- Strict episode-disjoint train/test split & inner episode-disjoint K-fold CV for Ridge lambda
  (enforces zero temporal autocorrelation leakage across episodes, cf. INTACT Fig. 4 & App. K).
- INTACT transition feature builder ``[z_t; z_{t+1}; z_{t+1} - z_t; z_t * z_{t+1}]``.
- Dual Frozen Ridge Probe (``Clean->Pert`` vs ``Pert->Pert``) across 4 targets:
  1. Expert action chunk (``R^2_act``)
  2. Target object 3D pose / relative offset (``R^2_obj``)
  3. Visual-only EEF 6-DoF pose (``R^2_eef|vis``)
  4. 40-way Task ID linear classification (``Acc_task``)
- Clean <-> Perturbed Linear Gauge Control (INTACT Appendix G):
  Fits ``W_gauge: z_pert -> z_hat_clean`` on ``N_cal in {16, 64}`` calibration episodes plus a
  mandatory Shuffled-Pair null map ``W_shuf``; exposes ``.transform(z)`` for live closed-loop
  injection via ``GaugeInjectionHook``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

from .probes_geometry import pointwise_r2


DEFAULT_LAMBDAS: tuple[float, ...] = (1e-3, 1e-2, 1e-1, 1.0, 10.0, 1e2, 1e3)


# ---------------------------------------------------------------------------
# Strict Episode-Disjoint Splitting & INTACT Transition Features
# ---------------------------------------------------------------------------


def episode_disjoint_split(
    episode_ids: Sequence[Any],
    *,
    test_fraction: float = 0.20,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Split frame indices strictly by unique ``episode_id`` (zero episode overlap)."""
    ep = np.asarray(episode_ids)
    uniq = np.unique(ep)
    if uniq.size < 2:
        raise ValueError(f"Need >= 2 unique episodes for episode-disjoint split; got {uniq.size}")
    rng = np.random.default_rng(int(seed))
    perm = rng.permutation(uniq.size)
    n_test = max(1, min(uniq.size - 1, int(round(uniq.size * float(test_fraction)))))
    test_eps = set(uniq[perm[:n_test]].tolist())
    test_mask = np.array([e in test_eps for e in ep.tolist()], dtype=bool)
    train_idx = np.flatnonzero(~test_mask)
    test_idx = np.flatnonzero(test_mask)
    assert set(ep[train_idx].tolist()).isdisjoint(set(ep[test_idx].tolist()))
    return train_idx, test_idx


def build_intact_transition_features(
    z: np.ndarray,
    episode_ids: Sequence[Any],
    *,
    stride: int = 1,
) -> tuple[np.ndarray, np.ndarray]:
    """Construct INTACT Fig. 4 transition features ``[z_t; z_{t+s}; z_{t+s}-z_t; z_t*z_{t+s}]``.

    Strictly respects episode boundaries (never pairs last frame of ep i with first frame of ep i+1).
    Returns ``(features, valid_start_indices)``.
    """
    arr = np.asarray(z, dtype=np.float64)
    ep = np.asarray(episode_ids)
    s = max(1, int(stride))
    valid_starts: list[int] = []
    for i in range(arr.shape[0] - s):
        if ep[i] == ep[i + s]:
            valid_starts.append(i)
    if not valid_starts:
        raise ValueError(f"No intra-episode transitions found for stride={s}")
    idx = np.asarray(valid_starts, dtype=np.int64)
    zt = arr[idx]
    znext = arr[idx + s]
    feats = np.concatenate([zt, znext, znext - zt, zt * znext], axis=1)
    return feats, idx


# ---------------------------------------------------------------------------
# Closed-Form Multi-Output Ridge Solver (SVD-accelerated, Episode-Disjoint CV)
# ---------------------------------------------------------------------------


@dataclass
class FrozenRidgeModel:
    """Closed-form standardized multi-output Ridge regression model."""

    weight: np.ndarray        # (D_in, D_out)
    bias: np.ndarray          # (D_out,)
    x_mean: np.ndarray        # (1, D_in)
    x_scale: np.ndarray       # (1, D_in)
    best_lambda: float

    def predict(self, x: np.ndarray) -> np.ndarray:
        ax = np.asarray(x, dtype=np.float64)
        single = ax.ndim == 1
        if single:
            ax = ax.reshape(1, -1)
        x_std = (ax - self.x_mean) / self.x_scale
        out = x_std @ self.weight + self.bias[None, :]
        return out[0] if single else out


def _fit_ridge_svd(
    x_train: np.ndarray,
    y_train: np.ndarray,
    lambdas: Sequence[float],
    *,
    standardize_x: bool = True,
) -> tuple[list[FrozenRidgeModel], np.ndarray]:
    """Fit Ridge for every lambda in a single thin SVD call."""
    ax = np.asarray(x_train, dtype=np.float64)
    ay = np.asarray(y_train, dtype=np.float64)
    if ay.ndim == 1:
        ay = ay[:, None]
    x_mean = np.mean(ax, axis=0, keepdims=True)
    if standardize_x:
        x_std = np.std(ax, axis=0, keepdims=True)
        x_scale = np.where(x_std > 1e-8, x_std, 1.0)
    else:
        x_scale = np.ones((1, ax.shape[1]), dtype=np.float64)
    xs = (ax - x_mean) / x_scale
    y_mean = np.mean(ay, axis=0)
    yc = ay - y_mean[None, :]

    u, s, vt = np.linalg.svd(xs, full_matrices=False)
    uty = u.T @ yc
    models: list[FrozenRidgeModel] = []
    for lam in lambdas:
        filt = s / (s * s + float(lam))
        w = vt.T @ (filt[:, None] * uty)
        models.append(
            FrozenRidgeModel(
                weight=w,
                bias=y_mean.copy(),
                x_mean=x_mean.copy(),
                x_scale=x_scale.copy(),
                best_lambda=float(lam),
            )
        )
    return models, np.asarray(lambdas, dtype=np.float64)


def fit_episode_disjoint_ridge_cv(
    x_train: np.ndarray,
    y_train: np.ndarray,
    train_episode_ids: Sequence[Any],
    *,
    lambdas: Sequence[float] = DEFAULT_LAMBDAS,
    n_folds: int = 4,
    standardize_x: bool = True,
    seed: int = 0,
) -> FrozenRidgeModel:
    """Select Ridge regularization via inner episode-disjoint K-fold CV and refit on all train."""
    ep = np.asarray(train_episode_ids)
    uniq = np.unique(ep)
    k_folds = min(int(n_folds), int(uniq.size))
    if k_folds < 2 or len(lambdas) == 1:
        models, _ = _fit_ridge_svd(x_train, y_train, [lambdas[0]], standardize_x=standardize_x)
        return models[0]

    rng = np.random.default_rng(int(seed))
    shuffled_eps = uniq[rng.permutation(uniq.size)]
    fold_eps = np.array_split(shuffled_eps, k_folds)
    cv_mse = np.zeros(len(lambdas), dtype=np.float64)

    ay = np.asarray(y_train, dtype=np.float64)
    if ay.ndim == 1:
        ay = ay[:, None]

    for fold in fold_eps:
        val_set = set(fold.tolist())
        val_mask = np.array([e in val_set for e in ep.tolist()], dtype=bool)
        tr_idx = np.flatnonzero(~val_mask)
        va_idx = np.flatnonzero(val_mask)
        if tr_idx.size < 2 or va_idx.size < 1:
            continue
        models, _ = _fit_ridge_svd(
            x_train[tr_idx], ay[tr_idx], lambdas, standardize_x=standardize_x
        )
        for j, m in enumerate(models):
            pred = m.predict(x_train[va_idx])
            cv_mse[j] += float(np.mean((pred - ay[va_idx]) ** 2))

    best_lam = float(lambdas[int(np.argmin(cv_mse))])
    final_models, _ = _fit_ridge_svd(x_train, ay, [best_lam], standardize_x=standardize_x)
    return final_models[0]


# ---------------------------------------------------------------------------
# Pillar 2: Dual Frozen Ridge Probe (Clean->Pert vs Pert->Pert)
# ---------------------------------------------------------------------------


def evaluate_dual_ridge_regression(
    z_clean: np.ndarray,
    z_pert: np.ndarray,
    y_target: np.ndarray,
    episode_ids: Sequence[Any],
    *,
    test_fraction: float = 0.20,
    lambdas: Sequence[float] = DEFAULT_LAMBDAS,
    seed: int = 0,
) -> dict[str, Any]:
    """Dual episode-disjoint Ridge probe separating coordinate shift from info erasure.

    Computes:
    - ``clean_to_clean_r2``: Reference decodability on clean representations.
    - ``clean_to_pert_r2``: Probe trained on clean, evaluated on perturbed (shift sensitivity).
    - ``pert_to_pert_r2``: Probe trained & evaluated on perturbed (surviving linear information).
    - ``diagnosis``: ``"linearly_recoverable_shift"`` if Clean->Pert drops while Pert->Pert stays high,
      ``"irreversible_info_loss"`` if Pert->Pert also drops sharply, else ``"robust_preserved"``.
    """
    zc = np.asarray(z_clean, dtype=np.float64)
    zp = np.asarray(z_pert, dtype=np.float64)
    yt = np.asarray(y_target, dtype=np.float64)
    if yt.ndim == 1:
        yt = yt[:, None]
    elif yt.ndim > 2:
        yt = yt.reshape(yt.shape[0], -1)

    tr, te = episode_disjoint_split(episode_ids, test_fraction=test_fraction, seed=seed)
    ep_tr = np.asarray(episode_ids)[tr]

    m_clean = fit_episode_disjoint_ridge_cv(zc[tr], yt[tr], ep_tr, lambdas=lambdas, seed=seed)
    m_pert = fit_episode_disjoint_ridge_cv(zp[tr], yt[tr], ep_tr, lambdas=lambdas, seed=seed)

    r2_c2c = pointwise_r2(yt[te], m_clean.predict(zc[te]))
    r2_c2p = pointwise_r2(yt[te], m_clean.predict(zp[te]))
    r2_p2p = pointwise_r2(yt[te], m_pert.predict(zp[te]))

    shift_drop = r2_c2c - r2_c2p
    info_drop = r2_c2c - r2_p2p
    if info_drop >= 0.20:
        diag = "irreversible_info_loss"
    elif shift_drop >= 0.15 and info_drop < 0.10:
        diag = "linearly_recoverable_shift"
    else:
        diag = "robust_preserved"

    return {
        "clean_to_clean_r2": float(r2_c2c),
        "clean_to_pert_r2": float(r2_c2p),
        "pert_to_pert_r2": float(r2_p2p),
        "shift_drop_r2": float(shift_drop),
        "info_loss_r2": float(info_drop),
        "best_lambda_clean": m_clean.best_lambda,
        "best_lambda_pert": m_pert.best_lambda,
        "n_train_frames": int(tr.size),
        "n_test_frames": int(te.size),
        "diagnosis": diag,
    }


def evaluate_dual_task_id_probe(
    z_clean: np.ndarray,
    z_pert: np.ndarray,
    task_ids: Sequence[Any],
    episode_ids: Sequence[Any],
    *,
    test_fraction: float = 0.20,
    lambdas: Sequence[float] = DEFAULT_LAMBDAS,
    seed: int = 0,
) -> dict[str, Any]:
    """Episode-disjoint multi-class linear Ridge probe for 40-way Task-ID classification."""
    zc = np.asarray(z_clean, dtype=np.float64)
    zp = np.asarray(z_pert, dtype=np.float64)
    t_arr = np.asarray(task_ids)
    classes, y_int = np.unique(t_arr, return_inverse=True)
    n_classes = int(classes.size)
    if n_classes < 2:
        raise ValueError(f"Task-ID probe requires >= 2 distinct tasks; got {n_classes}")
    y_onehot = np.eye(n_classes, dtype=np.float64)[y_int]

    tr, te = episode_disjoint_split(episode_ids, test_fraction=test_fraction, seed=seed)
    ep_tr = np.asarray(episode_ids)[tr]

    m_clean = fit_episode_disjoint_ridge_cv(zc[tr], y_onehot[tr], ep_tr, lambdas=lambdas, seed=seed)
    m_pert = fit_episode_disjoint_ridge_cv(zp[tr], y_onehot[tr], ep_tr, lambdas=lambdas, seed=seed)

    acc_c2c = float(np.mean(np.argmax(m_clean.predict(zc[te]), axis=1) == y_int[te]))
    acc_c2p = float(np.mean(np.argmax(m_clean.predict(zp[te]), axis=1) == y_int[te]))
    acc_p2p = float(np.mean(np.argmax(m_pert.predict(zp[te]), axis=1) == y_int[te]))

    return {
        "n_classes": n_classes,
        "clean_to_clean_acc": acc_c2c,
        "clean_to_pert_acc": acc_c2p,
        "pert_to_pert_acc": acc_p2p,
        "shift_drop_acc": acc_c2c - acc_c2p,
        "info_loss_acc": acc_c2c - acc_p2p,
        "n_train_frames": int(tr.size),
        "n_test_frames": int(te.size),
    }


# ---------------------------------------------------------------------------
# Pillar 4: Clean <-> Perturbed Linear Gauge Control (INTACT Appendix G)
# ---------------------------------------------------------------------------


@dataclass
class LinearGaugeMap:
    """Affine alignment ``z_pert -> z_hat_clean`` for live closed-loop Gauge Control.

    Supports optional top-``pca_dim`` projection when raw feature width exceeds calibration
    sample size (preventing ill-conditioning at ``N_cal in {16, 64}`` episodes).
    """

    ridge_model: FrozenRidgeModel
    pca_mean: np.ndarray | None = None        # (1, D)
    pca_components: np.ndarray | None = None  # (D, K)
    is_shuffled_null: bool = False
    n_cal_episodes: int = 0
    offline_r2_val: float = float("nan")

    def transform(self, z_pert: np.ndarray) -> np.ndarray:
        """Map perturbed latent(s) ``(..., D)`` into aligned clean latent space."""
        arr = np.asarray(z_pert, dtype=np.float64)
        orig_shape = arr.shape
        flat = arr.reshape(-1, orig_shape[-1])
        if self.pca_components is not None and self.pca_mean is not None:
            proj = (flat - self.pca_mean) @ self.pca_components
            aligned = self.ridge_model.predict(proj)
        else:
            aligned = self.ridge_model.predict(flat)
        return aligned.reshape(orig_shape).astype(z_pert.dtype, copy=False)


def fit_gauge_control_maps(
    z_pert: np.ndarray,
    z_clean: np.ndarray,
    episode_ids: Sequence[Any],
    *,
    n_cal_episodes: int = 64,
    pca_dim: int | None = None,
    lambdas: Sequence[float] = DEFAULT_LAMBDAS,
    seed: int = 0,
) -> tuple[LinearGaugeMap, LinearGaugeMap, dict[str, Any]]:
    """Fit matched ``W_gauge`` and mandatory Shuffled-Pair null ``W_shuf`` (INTACT App. G).

    Calibration episodes are sampled strictly by ``episode_id``; remaining episodes serve as
    held-out offline validation to verify reconstruction R^2 before live closed-loop rollout.
    """
    zp = np.asarray(z_pert, dtype=np.float64)
    zc = np.asarray(z_clean, dtype=np.float64)
    if zp.shape != zc.shape or zp.ndim != 2:
        raise ValueError(f"Gauge maps require identical 2-D arrays; got {zp.shape} vs {zc.shape}")

    ep = np.asarray(episode_ids)
    uniq = np.unique(ep)
    rng = np.random.default_rng(int(seed))
    perm_eps = uniq[rng.permutation(uniq.size)]
    k_cal = min(int(n_cal_episodes), max(1, uniq.size - 1)) if uniq.size > 1 else 1
    cal_set = set(perm_eps[:k_cal].tolist())
    cal_mask = np.array([e in cal_set for e in ep.tolist()], dtype=bool)
    cal_idx = np.flatnonzero(cal_mask)
    val_idx = np.flatnonzero(~cal_mask)

    pca_mean: np.ndarray | None = None
    pca_comp: np.ndarray | None = None
    x_cal = zp[cal_idx]
    x_val = zp[val_idx] if val_idx.size > 0 else zp[cal_idx]
    y_cal = zc[cal_idx]
    y_val = zc[val_idx] if val_idx.size > 0 else zc[cal_idx]

    if pca_dim is not None and int(pca_dim) < zp.shape[1]:
        pca_mean = np.mean(x_cal, axis=0, keepdims=True)
        _, _, vt = np.linalg.svd(x_cal - pca_mean, full_matrices=False)
        k_pca = min(int(pca_dim), vt.shape[0])
        pca_comp = vt[:k_pca].T
        x_cal_in = (x_cal - pca_mean) @ pca_comp
        x_val_in = (x_val - pca_mean) @ pca_comp
    else:
        x_cal_in = x_cal
        x_val_in = x_val

    ep_cal = ep[cal_idx]
    m_matched = fit_episode_disjoint_ridge_cv(
        x_cal_in, y_cal, ep_cal, lambdas=lambdas, standardize_x=False, seed=seed
    )

    # Shuffled-pair null control: permute target clean rows across calibration samples.
    shuf_perm = rng.permutation(y_cal.shape[0])
    m_shuf = fit_episode_disjoint_ridge_cv(
        x_cal_in, y_cal[shuf_perm], ep_cal, lambdas=lambdas, standardize_x=False, seed=seed + 1
    )

    r2_matched = pointwise_r2(y_val, m_matched.predict(x_val_in))
    r2_shuf = pointwise_r2(y_val, m_shuf.predict(x_val_in))

    gauge_map = LinearGaugeMap(
        ridge_model=m_matched,
        pca_mean=pca_mean,
        pca_components=pca_comp,
        is_shuffled_null=False,
        n_cal_episodes=k_cal,
        offline_r2_val=r2_matched,
    )
    null_map = LinearGaugeMap(
        ridge_model=m_shuf,
        pca_mean=pca_mean,
        pca_components=pca_comp,
        is_shuffled_null=True,
        n_cal_episodes=k_cal,
        offline_r2_val=r2_shuf,
    )
    summary = {
        "n_cal_episodes": int(k_cal),
        "n_cal_frames": int(cal_idx.size),
        "n_val_frames": int(val_idx.size),
        "pca_dim": int(pca_comp.shape[1]) if pca_comp is not None else None,
        "offline_r2_matched": float(r2_matched),
        "offline_r2_shuffled_null": float(r2_shuf),
        "best_lambda_matched": m_matched.best_lambda,
    }
    return gauge_map, null_map, summary
