"""VLA-Diag v2.0 — Layer 3 Root-Cause Attribution & INTACT-Grade White-Box Probing.

Implements the frozen contract in ``LAYER3_ATTRIBUTION_SPEC.md``:
- Stage 3A: Zero-training engineering, format, and control-schedule controls (3A-1 ~ 3A-4).
- Stage 3B/3C: Metrics, matched Clean-Only SFT scoring, 3-axis OOD, and Type A/B/C/D/Mixed rules.
- Stage 3D: INTACT-inspired 6-pillar white-box representation & control-dynamics probes
  (SRS/r_eff, episode-disjoint dual Ridge, layer-wise CKA/kNN-15, live closed-loop linear
  Gauge Control, 4-channel forward Shuffle Response Delta_sep, attention/IG hooks, and
  trajectory/gradient conflict diagnostics).
"""

from .stats import (
    AttributionVerdict,
    classify_root_cause,
    compute_recovery_ratio,
    exact_mcnemar_test,
    first_difference_correlation,
    holm_bonferroni,
    pearson_r,
    spearman_rho,
    suite_stratified_paired_bootstrap_ci,
    task_centered_partial_correlation,
)

__version__ = "2.0.0"

__all__ = [
    "__version__",
    "AttributionVerdict",
    "classify_root_cause",
    "compute_recovery_ratio",
    "exact_mcnemar_test",
    "first_difference_correlation",
    "holm_bonferroni",
    "pearson_r",
    "spearman_rho",
    "suite_stratified_paired_bootstrap_ci",
    "task_centered_partial_correlation",
]
