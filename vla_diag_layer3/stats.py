"""Statistical tests, recovery metrics, and Layer 3 attribution rules (pure NumPy/stdlib).

Implements:
- Exact two-sided McNemar test on paired binary episode outcomes (log-gamma binomial, overflow-safe).
- Suite-stratified task-clustered paired bootstrap 95% CIs (B = 10,000 vectorized).
- Holm-Bonferroni family-wise error correction.
- Pearson, Spearman, First-Difference (r_Delta), and task/epoch-centered partial correlations
  (matching INTACT Table XVIII).
- Frozen VLA-Diag v2.0 Layer 3 recovery ratios (R_eng, R_ID, R_OOD, SER, CTR) and
  Section 6.1 Type A / B / C / D / Mixed decision rules.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np


# ---------------------------------------------------------------------------
# Exact McNemar test on paired binary outcomes
# ---------------------------------------------------------------------------


def _log_binom_pmf_half(n: int, k: int) -> float:
    """Compute log(C(n, k) * 2^{-n}) without overflow."""
    return (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        - n * math.log(2.0)
    )


def exact_mcnemar_test(
    outcomes_a: Sequence[bool | int],
    outcomes_b: Sequence[bool | int],
) -> dict[str, Any]:
    """Exact two-sided McNemar test for paired binary episode outcomes.

    Args:
        outcomes_a: Baseline / reference binary successes (e.g., perturbed or Clean-Only ctrl).
        outcomes_b: Intervened / candidate binary successes (e.g., Stage 3A fixed or Stage 3B aug).

    Returns:
        Dict containing discordant counts ``a_only`` (a=1, b=0), ``b_only`` (a=0, b=1),
        concordant counts, ``n_pairs``, and exact two-sided ``p_value``.
    """
    a = np.asarray(outcomes_a, dtype=bool).reshape(-1)
    b = np.asarray(outcomes_b, dtype=bool).reshape(-1)
    if a.shape != b.shape:
        raise ValueError(f"Paired outcomes must share shape; got {a.shape} vs {b.shape}")
    a_only = int(np.sum(a & ~b))
    b_only = int(np.sum(~a & b))
    both_ok = int(np.sum(a & b))
    both_fail = int(np.sum(~a & ~b))
    n_disc = a_only + b_only
    if n_disc == 0:
        p_val = 1.0
    else:
        k_min = min(a_only, b_only)
        # Sum tail probabilities in log-space for numerical stability up to large n.
        log_terms = [_log_binom_pmf_half(n_disc, i) for i in range(k_min + 1)]
        m = max(log_terms)
        tail = math.exp(m) * sum(math.exp(lt - m) for lt in log_terms)
        p_val = min(1.0, 2.0 * tail)
    return {
        "n_pairs": int(a.size),
        "both_success": both_ok,
        "both_fail": both_fail,
        "a_only_success": a_only,
        "b_only_success": b_only,
        "n_discordant": n_disc,
        "p_value": float(p_val),
    }


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values preserving input order."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(float(p) for p in p_values), key=lambda kv: kv[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, p * (m - rank))
        running_max = max(running_max, val)
        adjusted[orig_idx] = running_max
    return adjusted


# ---------------------------------------------------------------------------
# Suite-stratified task-clustered paired bootstrap 95% CI
# ---------------------------------------------------------------------------


def suite_stratified_paired_bootstrap_ci(
    suites: Sequence[str],
    task_ids: Sequence[Any],
    num_a: Sequence[float | int | bool],
    num_b: Sequence[float | int | bool] | None = None,
    *,
    mode: str = "diff",
    ref_clean: Sequence[float | int | bool] | None = None,
    ref_pert: Sequence[float | int | bool] | None = None,
    n_bootstrap: int = 10_000,
    alpha: float = 0.05,
    seed: int = 0,
    min_gap: float = 1e-6,
) -> dict[str, Any]:
    """Suite-stratified task-clustered paired bootstrap CI (VLA-Diag Sec. 4.3).

    Resamples task IDs with replacement independently within each suite, preserving
    paired seed outcomes inside every task cluster.

    Supported ``mode`` values:
    - ``"mean"``: mean of ``num_a``.
    - ``"diff"``: mean(``num_b``) - mean(``num_a``).
    - ``"rr"``: mean(``num_b``) / mean(``num_a``) (relative robustness; ``num_a`` = clean).
    - ``"recovery"``: (mean(``num_b``) - mean(``num_a``)) / (mean(``ref_clean``) - mean(``ref_pert``)).
      Defaults ``ref_pert = num_a`` if omitted.
    """
    n = len(suites)
    if len(task_ids) != n or len(num_a) != n:
        raise ValueError("suites, task_ids, and num_a must have equal length")
    arr_a = np.asarray(num_a, dtype=np.float64)
    arr_b = np.asarray(num_b, dtype=np.float64) if num_b is not None else None
    arr_c = np.asarray(ref_clean, dtype=np.float64) if ref_clean is not None else None
    arr_p = np.asarray(ref_pert, dtype=np.float64) if ref_pert is not None else arr_a

    # Aggregate into per-(suite, task_id) clusters for fast vectorized resampling.
    suite_to_tasks: dict[str, dict[Any, list[int]]] = {}
    for idx in range(n):
        s = str(suites[idx])
        t = task_ids[idx]
        suite_to_tasks.setdefault(s, {}).setdefault(t, []).append(idx)

    suite_names = sorted(suite_to_tasks.keys())
    cluster_counts: list[float] = []
    cluster_sum_a: list[float] = []
    cluster_sum_b: list[float] = []
    cluster_sum_c: list[float] = []
    cluster_sum_p: list[float] = []
    suite_slices: list[tuple[int, int]] = []

    offset = 0
    for s in suite_names:
        tmap = suite_to_tasks[s]
        for t in sorted(tmap.keys(), key=str):
            idxs = tmap[t]
            cluster_counts.append(float(len(idxs)))
            cluster_sum_a.append(float(np.sum(arr_a[idxs])))
            cluster_sum_b.append(float(np.sum(arr_b[idxs])) if arr_b is not None else 0.0)
            cluster_sum_c.append(float(np.sum(arr_c[idxs])) if arr_c is not None else 0.0)
            cluster_sum_p.append(float(np.sum(arr_p[idxs])))
        suite_slices.append((offset, offset + len(tmap)))
        offset += len(tmap)

    c_cnt = np.asarray(cluster_counts, dtype=np.float64)
    c_a = np.asarray(cluster_sum_a, dtype=np.float64)
    c_b = np.asarray(cluster_sum_b, dtype=np.float64)
    c_c = np.asarray(cluster_sum_c, dtype=np.float64)
    c_p = np.asarray(cluster_sum_p, dtype=np.float64)

    def _eval_stat(tot_cnt: np.ndarray, tot_a: np.ndarray, tot_b: np.ndarray,
                   tot_c: np.ndarray, tot_p: np.ndarray) -> np.ndarray:
        ma = tot_a / np.maximum(tot_cnt, 1.0)
        mb = tot_b / np.maximum(tot_cnt, 1.0)
        mc = tot_c / np.maximum(tot_cnt, 1.0)
        mp = tot_p / np.maximum(tot_cnt, 1.0)
        if mode == "mean":
            return ma
        if mode == "diff":
            if arr_b is None:
                raise ValueError("mode='diff' requires num_b")
            return mb - ma
        if mode == "rr":
            if arr_b is None:
                raise ValueError("mode='rr' requires num_b")
            return np.where(ma > min_gap, mb / np.maximum(ma, min_gap), np.nan)
        if mode == "recovery":
            if arr_b is None or arr_c is None:
                raise ValueError("mode='recovery' requires num_b and ref_clean")
            denom = mc - mp
            return np.where(np.abs(denom) > min_gap, (mb - ma) / np.where(np.abs(denom) > min_gap, denom, 1.0), np.nan)
        raise ValueError(f"Unsupported bootstrap mode: {mode!r}")

    point = float(
        _eval_stat(
            np.array([np.sum(c_cnt)]),
            np.array([np.sum(c_a)]),
            np.array([np.sum(c_b)]),
            np.array([np.sum(c_c)]),
            np.array([np.sum(c_p)]),
        )[0]
    )

    rng = np.random.default_rng(int(seed))
    boot_cnt = np.zeros(n_bootstrap, dtype=np.float64)
    boot_a = np.zeros(n_bootstrap, dtype=np.float64)
    boot_b = np.zeros(n_bootstrap, dtype=np.float64)
    boot_c = np.zeros(n_bootstrap, dtype=np.float64)
    boot_p = np.zeros(n_bootstrap, dtype=np.float64)

    for lo, hi in suite_slices:
        k = hi - lo
        draw = rng.integers(lo, hi, size=(n_bootstrap, k))
        boot_cnt += np.sum(c_cnt[draw], axis=1)
        boot_a += np.sum(c_a[draw], axis=1)
        if arr_b is not None:
            boot_b += np.sum(c_b[draw], axis=1)
        if arr_c is not None:
            boot_c += np.sum(c_c[draw], axis=1)
        boot_p += np.sum(c_p[draw], axis=1)

    boot_vals = _eval_stat(boot_cnt, boot_a, boot_b, boot_c, boot_p)
    finite = boot_vals[np.isfinite(boot_vals)]
    if finite.size == 0:
        ci_lo, ci_hi, std = float("nan"), float("nan"), float("nan")
    else:
        ci_lo = float(np.quantile(finite, alpha / 2.0))
        ci_hi = float(np.quantile(finite, 1.0 - alpha / 2.0))
        std = float(np.std(finite, ddof=1))

    return {
        "point": point,
        "ci95": [ci_lo, ci_hi],
        "se": std,
        "n_episodes": n,
        "n_tasks": int(c_cnt.size),
        "n_suites": len(suite_names),
        "n_bootstrap": int(n_bootstrap),
        "valid_bootstrap_frac": float(finite.size / max(1, n_bootstrap)),
    }


# ---------------------------------------------------------------------------
# Correlation diagnostics (INTACT Table XVIII & XX)
# ---------------------------------------------------------------------------


def pearson_r(x: Sequence[float], y: Sequence[float]) -> float:
    ax = np.asarray(x, dtype=np.float64).reshape(-1)
    ay = np.asarray(y, dtype=np.float64).reshape(-1)
    if ax.size != ay.size or ax.size < 2:
        return float("nan")
    ax = ax - np.mean(ax)
    ay = ay - np.mean(ay)
    denom = float(np.linalg.norm(ax) * np.linalg.norm(ay))
    if denom <= 1e-12:
        return float("nan")
    return float(np.dot(ax, ay) / denom)


def _rankdata(arr: np.ndarray) -> np.ndarray:
    """Average-tie ranking without scipy."""
    order = np.argsort(arr, kind="mergesort")
    ranks = np.empty_like(order, dtype=np.float64)
    sorted_vals = arr[order]
    n = arr.size
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        ranks[order[i : j + 1]] = avg_rank
        i = j + 1
    return ranks


def spearman_rho(x: Sequence[float], y: Sequence[float]) -> float:
    ax = np.asarray(x, dtype=np.float64).reshape(-1)
    ay = np.asarray(y, dtype=np.float64).reshape(-1)
    if ax.size != ay.size or ax.size < 2:
        return float("nan")
    return pearson_r(_rankdata(ax), _rankdata(ay))


def first_difference_correlation(
    x_before: Sequence[float],
    x_after: Sequence[float],
    y_before: Sequence[float],
    y_after: Sequence[float],
) -> dict[str, float]:
    """INTACT Table XVIII first-difference correlation (Delta metric vs Delta SR)."""
    dx = np.asarray(x_after, dtype=np.float64) - np.asarray(x_before, dtype=np.float64)
    dy = np.asarray(y_after, dtype=np.float64) - np.asarray(y_before, dtype=np.float64)
    return {
        "r_delta_pearson": pearson_r(dx, dy),
        "r_delta_spearman": spearman_rho(dx, dy),
        "n_diffs": int(dx.size),
    }


def task_centered_partial_correlation(
    x: Sequence[float],
    y: Sequence[float],
    group_ids: Sequence[Any],
) -> dict[str, float]:
    """Within-group (task/epoch) mean-subtracted partial correlation (INTACT Table XVIII/XX)."""
    ax = np.asarray(x, dtype=np.float64).copy()
    ay = np.asarray(y, dtype=np.float64).copy()
    groups: dict[Any, list[int]] = {}
    for idx, g in enumerate(group_ids):
        groups.setdefault(g, []).append(idx)
    for idxs in groups.values():
        ax[idxs] -= np.mean(ax[idxs])
        ay[idxs] -= np.mean(ay[idxs])
    return {
        "r_partial_pearson": pearson_r(ax, ay),
        "r_partial_spearman": spearman_rho(ax, ay),
        "n_groups": len(groups),
    }


# ---------------------------------------------------------------------------
# Layer 3 Recovery Ratios & Section 6.1 Attribution Decision Tree
# ---------------------------------------------------------------------------


def compute_recovery_ratio(
    sr_clean: float,
    sr_pert_base: float,
    sr_intervened: float,
    sr_control: float | None = None,
    *,
    min_gap: float = 0.10,
) -> float | None:
    """Compute normalized gap-closed recovery ratio.

    For Stage 3A: ``sr_control=None`` uses ``sr_pert_base`` as numerator baseline (``R_eng``).
    For Stage 3B/3C: pass matched Clean-Only SFT ``sr_control`` (``R_ID`` / ``R_OOD``).
    Returns ``None`` if the original drop ``sr_clean - sr_pert_base < min_gap`` (avoids noisy ratios).
    """
    gap = float(sr_clean) - float(sr_pert_base)
    if gap + 1e-12 < min_gap:
        return None
    baseline = float(sr_pert_base) if sr_control is None else float(sr_control)
    return float((float(sr_intervened) - baseline) / gap)


@dataclass(frozen=True)
class AttributionVerdict:
    tag: str
    dominant_root_cause: str
    needs_stage3d: bool
    rationale: str


def classify_root_cause(
    *,
    r_eng: float | None = None,
    r_id: float | None = None,
    r_ood: float | None = None,
    delta_clean_pp: float | None = None,
    delta_cross_pp: float | None = None,
    sr_clean: float | None = None,
    sr_pert_base: float | None = None,
    min_gap: float = 0.10,
    non_consuming: bool = False,
) -> AttributionVerdict:
    """Strict implementation of VLA-Diag v2.0 Section 6.1 falsifiable decision rules."""
    if non_consuming:
        return AttributionVerdict(
            tag="NC",
            dominant_root_cause="NC (Non-Consuming Input — Gate 0.3)",
            needs_stage3d=False,
            rationale="Model does not consume this perturbed input modality (Gate 0.3 NC sentinel).",
        )

    if (
        r_id is None
        and sr_clean is not None
        and sr_pert_base is not None
        and (float(sr_clean) - float(sr_pert_base)) + 1e-12 < float(min_gap)
    ):
        drop_pp = 100.0 * (float(sr_clean) - float(sr_pert_base))
        return AttributionVerdict(
            tag="Not-Affected",
            dominant_root_cause="Not-Affected (Base Drop < 10 pp Trigger)",
            needs_stage3d=False,
            rationale=(
                f"Base perturbation drop {drop_pp:.1f} pp < {100.0 * float(min_gap):.1f} pp "
                "trigger threshold (LAYER3_ATTRIBUTION_SPEC Sec. 3.3); Stage 3A/3B not triggered."
            ),
        )

    if r_eng is not None and r_eng >= 0.70:
        return AttributionVerdict(
            tag="Type A",
            dominant_root_cause="Type A (Engineering / Interface / Control Schedule)",
            needs_stage3d=False,
            rationale=f"Stage 3A zero-training recovery R_eng={r_eng:.3f} >= 0.70.",
        )

    if r_id is None:
        return AttributionVerdict(
            tag="Pending-3B",
            dominant_root_cause="Pending Stage 3B/3C",
            needs_stage3d=True,
            rationale="Stage 3A did not clear failure (R_eng < 0.70); requires Stage 3B/3C.",
        )

    collateral_collapse = (
        (delta_clean_pp is not None and delta_clean_pp < -10.0)
        or (delta_cross_pp is not None and delta_cross_pp < -10.0)
    )
    if r_id < 0.40 or collateral_collapse:
        return AttributionVerdict(
            tag="Type D",
            dominant_root_cause="Type D (Representation / Architecture Bottleneck)",
            needs_stage3d=True,
            rationale=(
                f"Low ID ceiling R_ID={r_id:.3f} (<0.40) or collateral collapse "
                f"(delta_clean={delta_clean_pp}, delta_cross={delta_cross_pp})."
            ),
        )

    if r_id < 0.60:
        return AttributionVerdict(
            tag="Mixed / Partial",
            dominant_root_cause="Mixed / Partial (Borderline ID Repair)",
            needs_stage3d=True,
            rationale=f"Borderline R_ID={r_id:.3f} in [0.40, 0.60); routed to Stage 3D.",
        )

    # r_id >= 0.60 -> check Stage 3C OOD axes
    if r_ood is None:
        return AttributionVerdict(
            tag="Pending-3C",
            dominant_root_cause="Pending Stage 3C OOD",
            needs_stage3d=False,
            rationale=f"High R_ID={r_id:.3f} >= 0.60; awaiting Stage 3C OOD probes.",
        )

    if r_ood < 0.35 or (r_id - r_ood) >= 0.30:
        return AttributionVerdict(
            tag="Type C",
            dominant_root_cause="Type C (OOD Generalization Bottleneck)",
            needs_stage3d=True,
            rationale=f"High R_ID={r_id:.3f} but low R_OOD={r_ood:.3f} (gap={r_id - r_ood:.3f}).",
        )

    clean_ok = True if delta_clean_pp is None else (delta_clean_pp >= -3.0)
    if r_ood >= 0.50 and clean_ok:
        return AttributionVerdict(
            tag="Type B",
            dominant_root_cause="Type B (Data Coverage Gap)",
            needs_stage3d=False,
            rationale=(
                f"Strong ID & OOD repair (R_ID={r_id:.3f}, R_OOD={r_ood:.3f}) "
                f"with preserved Clean (delta_clean={delta_clean_pp} pp)."
            ),
        )

    return AttributionVerdict(
        tag="Mixed / Partial",
        dominant_root_cause="Mixed / Partial (Borderline OOD or Clean Trade-off)",
        needs_stage3d=True,
        rationale=(
            f"Borderline R_OOD={r_ood:.3f} or Clean drop delta_clean={delta_clean_pp} pp; "
            "routed to Stage 3D white-box decomposition."
        ),
    )


def aggregate_layer3a_condition(
    clean_rows: Sequence[Mapping[str, Any]],
    pert_rows: Sequence[Mapping[str, Any]],
    fixed_rows: Sequence[Mapping[str, Any]],
    *,
    n_bootstrap: int = 10_000,
    seed: int = 0,
    non_consuming: bool = False,
) -> dict[str, Any]:
    """Pair episode rows by ``(suite, task_id, seed_index)`` and compute Stage 3A stats."""
    def _index(rows: Sequence[Mapping[str, Any]]) -> dict[tuple[str, int, int], Mapping[str, Any]]:
        out: dict[tuple[str, int, int], Mapping[str, Any]] = {}
        for r in rows:
            key = (str(r["suite"]), int(r["task_id"]), int(r.get("seed_index", r.get("seed", 0))))
            out[key] = r
        return out

    idx_c = _index(clean_rows)
    idx_p = _index(pert_rows)
    idx_f = _index(fixed_rows)
    common_keys = sorted(set(idx_c) & set(idx_p) & set(idx_f))
    if not common_keys:
        raise ValueError("No overlapping (suite, task_id, seed_index) keys across clean/pert/fixed rows")

    suites = [k[0] for k in common_keys]
    tasks = [k[1] for k in common_keys]
    y_c = [bool(idx_c[k]["success"]) for k in common_keys]
    y_p = [bool(idx_p[k]["success"]) for k in common_keys]
    y_f = [bool(idx_f[k]["success"]) for k in common_keys]

    sr_clean = float(np.mean(y_c))
    sr_pert = float(np.mean(y_p))
    sr_fixed = float(np.mean(y_f))
    r_eng = None if non_consuming else compute_recovery_ratio(sr_clean, sr_pert, sr_fixed)
    boot = suite_stratified_paired_bootstrap_ci(
        suites,
        tasks,
        num_a=y_p,
        num_b=y_f,
        mode="recovery",
        ref_clean=y_c,
        ref_pert=y_p,
        n_bootstrap=n_bootstrap,
        seed=seed,
    )
    mcnemar = exact_mcnemar_test(y_p, y_f)
    verdict = classify_root_cause(
        r_eng=r_eng,
        sr_clean=sr_clean,
        sr_pert_base=sr_pert,
        non_consuming=non_consuming,
    )
    return {
        "n_episodes": len(common_keys),
        "n_tasks": len({(k[0], k[1]) for k in common_keys}),
        "sr_clean": sr_clean,
        "sr_pert_base": sr_pert,
        "sr_3a_fixed": sr_fixed,
        "r_eng": r_eng,
        "r_eng_ci95": [None, None] if r_eng is None else boot["ci95"],
        "mcnemar_p": mcnemar["p_value"],
        "mcnemar_detail": mcnemar,
        "verdict_3a": verdict.tag,
        "pass_to_3b": verdict.tag not in {"Type A", "Not-Affected", "NC"},
    }
